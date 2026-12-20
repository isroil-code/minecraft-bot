"""The Telegram side of the shop: what customers see and tap."""
import html
import logging
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote

from django.db import close_old_connections, connection
from django.utils import timezone

from . import services
from .models import (LANGUAGES, Customer, DiscountLevel, Mob, Mod, Order, PaymentMethod, Settings, SupportLink,
                     SupportMessage, TopUp, Transaction)
from .telegram import ApiError, NetworkError
from .texts import menu_page, money, t

log = logging.getLogger("shop")
esc = html.escape
MAX_STARS = 10000
MAX_TRANSFER = 100_000_000
PER_PAGE = 10
TROUBLE = (ApiError, NetworkError, OSError)


def button(text, data=None, **more):
    """Green, like the menu. Old Telegram apps just show their normal colour."""
    return {"text": text, "style": "success", **({"callback_data": data} if data else {}), **more}


def pairs(buttons):
    return [buttons[i:i + 2] for i in range(0, len(buttons), 2)]


class Bot:
    def __init__(self, api, username=""):
        self.api, self.username = api, username
        self.claim = secrets.token_urlsafe(12)
        self.upload_lock = threading.Lock()
        self.tries = {}                                                     # customer -> times of recent promo codes
        self.workers = [ThreadPoolExecutor(1) for _ in range(8)]            # one customer always gets the same worker, so taps stay in order

    # ---------------------------------------------------------------- incoming
    def handle(self, update):
        """Money first and in this thread: if it fails, the caller sees it and asks Telegram for the same update again."""
        message = update.get("message") or {}
        if "pre_checkout_query" in update:
            return self.check_out(update["pre_checkout_query"])
        if "successful_payment" in message:
            return self.stars_paid(message)
        if "refunded_payment" in message:
            return services.refunded_outside(message["refunded_payment"]["telegram_payment_charge_id"])
        if message.get("from") and message.get("chat", {}).get("type") == "private":
            self.later(message["from"]["id"], self.on_message, message)
        elif "callback_query" in update:
            self.later(update["callback_query"]["from"]["id"], self.on_button, update["callback_query"])

    def later(self, tg_id, job, *args):
        def run():
            close_old_connections()
            try:
                job(*args)
            except TROUBLE as e:
                log.warning("%s: %s", job.__name__, e)
            except Exception:
                log.exception("%s failed", job.__name__)
            finally:
                connection.close()
        return self.workers[tg_id % len(self.workers)].submit(run)

    def customer(self, user, invited_by=None):
        seen = {"name": " ".join(filter(None, (user.get("first_name"), user.get("last_name"))))[:130], "username": user.get("username", "")}
        customer, new = Customer.objects.get_or_create(tg_id=user["id"], defaults={
            **seen, "language": user.get("language_code", "")[:2] if user.get("language_code", "")[:2] in ("uz", "ru") else "uz", "invited_by": invited_by})
        now = timezone.now()
        if not new and ((customer.name, customer.username) != (seen["name"], seen["username"]) or (now - customer.seen_at).total_seconds() > 60):
            Customer.objects.filter(pk=customer.pk).update(**seen, seen_at=now)
        return customer

    def remember(self, customer, **state):
        customer.state = state
        Customer.objects.filter(pk=customer.pk).update(state=state)

    # ---------------------------------------------------------------- sending
    def say(self, tg_id, text, rows=None, **more):
        return self.api.call("sendMessage", chat_id=tg_id, text=text, parse_mode="HTML", link_preview_options={"is_disabled": True},
                             **({"reply_markup": {"inline_keyboard": rows}} if rows else {}), **more)

    def send_file(self, tg_id, item, kind, caption, rows=None):
        """Uploads a picture or mod once, then reuses Telegram's own copy. Returns the file id."""
        field, copy = ("photo", "photo_id") if kind == "photo" else ("file", "file_id")
        method = "sendPhoto" if kind == "photo" else "sendDocument"
        common = dict(chat_id=tg_id, caption=caption, parse_mode="HTML", reply_markup={"inline_keyboard": rows} if rows else None)

        def reuse():
            saved = type(item).objects.values_list(copy, flat=True).get(pk=item.pk)
            if not saved:
                return None
            try:
                self.api.call(method, **{kind: saved}, **common)
                return saved
            except ApiError as e:
                if e.code != 400 or "file" not in e.text.lower():
                    raise
                type(item).objects.filter(pk=item.pk).update(**{copy: ""})

        done = reuse()
        if done:
            return done
        with self.upload_lock:
            done = reuse()
            if done:
                return done
            file = getattr(item, field)
            sent = self.api.call(method, _timeout=300, _files={kind: file.path}, **common)
            new = (sent["photo"][-1] if kind == "photo" else sent["document"])["file_id"]
            type(item).objects.filter(pk=item.pk, **{field: file.name}).update(**{copy: new})
            return new

    def show(self, customer, old, text, rows, item=None):
        """Replaces the message whose button was tapped, or sends a new one. item: something with a photo."""
        photo = item if item and item.photo else None
        if old and not photo and "text" in old:
            try:
                return self.api.call("editMessageText", chat_id=customer.tg_id, message_id=old["message_id"], text=text, parse_mode="HTML",
                                     link_preview_options={"is_disabled": True}, reply_markup={"inline_keyboard": rows})
            except ApiError as e:
                if "not modified" in e.text:
                    return
        if photo:
            self.send_file(customer.tg_id, photo, "photo", text, rows)
        else:
            self.say(customer.tg_id, text, rows)
        if old and ("text" in old or "photo" in old):
            try:
                self.api.call("deleteMessage", chat_id=customer.tg_id, message_id=old["message_id"])
            except TROUBLE:
                pass

    def tell(self, customer, key, rows=None, **values):
        """A notice the customer didn't ask for just now. They may have blocked the bot, and that must not break anything."""
        try:
            self.say(customer.tg_id, t(key, customer.language, **values), rows)
            return True
        except TROUBLE as e:
            log.warning("notice to %s not delivered: %s", customer.tg_id, e)
            return False

    def tell_owners(self, text, rows=None):
        sent = []
        for owner in Customer.objects.filter(is_owner=True):
            try:
                sent.append((owner, self.say(owner.tg_id, text, rows)["message_id"]))
            except TROUBLE as e:
                log.warning("owner %s not reached: %s", owner.tg_id, e)
        return sent

    def row_home(self, c):
        return [button(t("home", c.language), "home")]

    # ---------------------------------------------------------------- pages
    def home(self, c, old=None):
        names = ("mods", "mobs", "orders", "referral", "account", "top_up", "contact", "help")
        keyboard = pairs([{"text": t(f"menu_{n}", c.language), "style": "success"} for n in names])
        if old:
            self.drop(c, old)
        self.api.call("sendMessage", chat_id=c.tg_id, text=t("welcome", c.language, shop=esc(Settings.get().shop_name)), parse_mode="HTML",
                      reply_markup={"keyboard": keyboard, "resize_keyboard": True, "is_persistent": True, "input_field_placeholder": t("menu_hint", c.language)})

    def drop(self, c, old):
        try:
            self.api.call("deleteMessage", chat_id=c.tg_id, message_id=old["message_id"])
        except TROUBLE:
            pass

    def tag(self, mod, c, owned):
        if mod.pk in owned:
            return t("yours", c.language)
        price = services.price_for(mod, c)
        return money(price, c.language) if price else t("free", c.language)

    @staticmethod
    def arrows(name, page, count):
        last = (count - 1) // PER_PAGE
        row = [button("◀️", f"{name}:{page - 1}")] if page > 0 else []
        return [row + ([button("▶️", f"{name}:{page + 1}")] if page < last else [])] if last > 0 else []

    def mods(self, c, old=None, page=0):
        found, owned = Mod.objects.filter(is_active=True), services.owned(c)
        count = found.count()
        page = min(page, max(0, count - 1) // PER_PAGE)
        rows = [[button(f"{m.name} · {self.tag(m, c, owned)}", f"mod:{m.pk}")] for m in found[page * PER_PAGE:(page + 1) * PER_PAGE]]
        self.show(c, old, t("mods", c.language) + ("" if rows else "\n\n" + t("empty", c.language)), rows + self.arrows("mods", page, count) + [self.row_home(c)])

    def mobs(self, c, old=None, page=0):
        found = Mob.objects.filter(mod__is_active=True)
        count = found.count()
        page = min(page, max(0, count - 1) // PER_PAGE)
        rows = pairs([button(m.name, f"mob:{m.pk}") for m in found[page * PER_PAGE:(page + 1) * PER_PAGE]])
        self.show(c, old, t("mobs", c.language) + ("" if rows else "\n\n" + t("empty", c.language)), rows + self.arrows("mobs", page, count) + [self.row_home(c)])

    def mob(self, c, old, pk):
        found = list(Mob.objects.filter(mod__is_active=True).select_related("mod"))
        place = next((i for i, m in enumerate(found) if m.pk == pk), None)
        if place is None:
            return self.mobs(c, old)
        mob = found[place]
        step = [button("◀️", f"mob:{found[place - 1].pk}"), button("▶️", f"mob:{found[(place + 1) % len(found)].pk}")] if len(found) > 1 else None
        rows = [[button(f"📦 {mob.mod.name} · {self.tag(mob.mod, c, services.owned(c))}", f"mod:{mob.mod_id}")], *([step] if step else []),
                [button(t("back", c.language), f"mobs:{place // PER_PAGE}")]]
        self.show(c, old, f"👾 <b>{esc(mob.name)}</b>\n{esc(mob.about(c.language))}\n\n" + t("mob_in", c.language, mod=esc(mob.mod.name)), rows, mob)

    def mod(self, c, old, pk, note=""):
        mod = Mod.objects.filter(pk=pk, is_active=True).first()
        if not mod:
            return self.mods(c, old)
        order = c.orders.filter(mod=mod, status=Order.Status.ACTIVE).first()
        price, percent = services.price_for(mod, c), services.discount(c)
        if order:
            line, action = t("bought_already", c.language), button(t("download", c.language), f"get:{order.pk}")
        elif not price:
            line, action = t("mod_price", c.language, price=t("free", c.language)), button(t("get_free", c.language), f"buy:{mod.pk}:0")
        else:
            line = (t("mod_discount", c.language, old=money(mod.price, c.language), price=money(price, c.language), percent=percent) if percent
                    else t("mod_price", c.language, price=money(price, c.language)))
            line += "\n" + t("your_balance", c.language, balance=money(c.balance, c.language))
            action = button(t("buy", c.language, price=money(price, c.language)), f"buy:{mod.pk}:{price}")
        count = mod.mobs.count()
        text = f"{note}📦 <b>{esc(mod.name)}</b> {esc(mod.version)}\n{esc(mod.about(c.language))}\n\n🎮 {esc(mod.game)}\n"
        text += (t("mod_inside", c.language, n=count) + "\n" if count else "") + f"\n{line}"
        self.show(c, old, text, [[action], [button(t("back", c.language), "mods:0")]], mod)

    def orders(self, c, old=None, page=0):
        found = c.orders.filter(status=Order.Status.ACTIVE).select_related("mod")
        count = found.count()
        page = min(page, max(0, count - 1) // PER_PAGE)
        rows = [[button(f"⬇️ {o.mod.name if o.mod else o.title} · #{o.pk}", f"get:{o.pk}")] for o in found[page * PER_PAGE:(page + 1) * PER_PAGE]]
        self.show(c, old, t("orders", c.language) if rows else t("menu_orders", c.language) + "\n\n" + t("empty", c.language),
                  rows + self.arrows("orders", page, count) + [self.row_home(c)])

    def account(self, c, old=None):
        L = c.language
        self.show(c, old, t("account", L, id=c.tg_id, balance=money(c.balance, L), percent=services.discount(c), deposited=money(c.deposited, L)),
                  [[button(t("add_money", L), "top_up"), button(t("get_discount", L), "discounts")],
                   [button(t("settings", L), "settings"), button(t("promo", L), "promo")], self.row_home(c)])

    def discounts(self, c, old=None):
        L, percent = c.language, services.discount(c)
        levels = [t("level", L, mark="✅" if d.deposited <= c.deposited else "🔒", name=esc(d.name), deposited=money(d.deposited, L), percent=d.percent) for d in DiscountLevel.objects.all()]
        self.show(c, old, t("discounts", L, levels="\n".join(levels) or t("empty", L), deposited=money(c.deposited, L), percent=percent),
                  [[button(t("add_money", L), "top_up")], [button(t("back", L), "account")]])

    def settings(self, c, old=None):
        self.show(c, old, t("choose_language", c.language), [[button(("✅ " if code == c.language else "") + name, f"lang:{code}")] for code, name in LANGUAGES] + [[button(t("back", c.language), "account")]])

    def referral(self, c, old=None):
        L, link = c.language, f"https://t.me/{self.username}?start=r{c.tg_id}"
        earned = sum(c.transactions.filter(kind=Transaction.Kind.REFERRAL).values_list("amount", flat=True))
        self.show(c, old, t("referral", L, percent=Settings.get().referral_percent, friends=c.invited.count(), earned=money(earned, L), link=link),
                  [[button(t("share", L), url=f"https://t.me/share/url?url={quote(link, safe='')}")], self.row_home(c)])

    def help(self, c, old=None):
        self.show(c, old, t("help", c.language), [[button(t("write", c.language), "contact")], self.row_home(c)])

    def terms(self, c, old=None):
        self.show(c, old, "📜 " + (esc(Settings.get().terms) or "–"), [self.row_home(c)])

    def contact(self, c, old=None):
        self.remember(c, step="message")
        self.say(c.tg_id, t("ask_message", c.language))

    def promo(self, c, old=None):
        self.remember(c, step="promo")
        self.say(c.tg_id, t("ask_promo", c.language))

    # ---------------------------------------------------------------- topping up
    def top_up(self, c, old=None):
        if not Settings.get().is_open:
            return self.show(c, old, t("closed", c.language), [self.row_home(c)])
        methods = [button(f"{m.emoji} {m.name}".strip(), f"pay:{m.pk}") for m in PaymentMethod.objects.filter(is_active=True)]
        self.show(c, old, t("top_up", c.language) + ("" if methods else "\n\n" + t("empty", c.language)), pairs(methods) + [self.row_home(c)])

    def ask_amount(self, c, old, pk):
        method, shop = PaymentMethod.objects.filter(pk=pk, is_active=True).first(), Settings.get()
        if not method or not shop.is_open:
            return self.top_up(c, old)
        self.remember(c, step="amount", method=pk)
        least = shop.min_top_up
        presets = [button(money(n, c.language), f"sum:{pk}:{n}") for n in (least, least * 2, least * 5, least * 10)]
        self.show(c, old, t("ask_amount", c.language, method=f"{method.emoji} <b>{esc(method.name)}</b>", least=money(least, c.language)),
                  pairs(presets) + [[button(t("back", c.language), "top_up")]])

    def amount(self, c, pk, text):
        method, shop = PaymentMethod.objects.filter(pk=pk, is_active=True).first(), Settings.get()
        if not method or not shop.is_open:
            return self.top_up(c)
        L, stars = c.language, method.kind == PaymentMethod.STARS
        digits = re.sub(r"[\s.,'’`_]|so'?m$|сум$", "", text.strip().lower())
        most = MAX_STARS * shop.star_rate if stars else MAX_TRANSFER
        if not re.fullmatch(r"[0-9]{1,10}", digits) or not shop.min_top_up <= int(digits) <= most:
            return self.say(c.tg_id, t("bad_amount", L, least=money(shop.min_top_up, L), most=money(most, L)))
        amount = int(digits)
        if stars:
            count = -(-amount // shop.star_rate)
            top_up = TopUp.objects.create(customer=c, method=method, method_name=method.name, amount=count * shop.star_rate, stars=count)
            self.remember(c)
            if top_up.amount != amount:
                self.say(c.tg_id, t("pay_stars", L, stars=count, amount=money(top_up.amount, L)))
            return self.api.call("sendInvoice", chat_id=c.tg_id, title=t("invoice_title", L), description=t("invoice_text", L, amount=money(top_up.amount, L)),
                                 payload=f"topup:{top_up.pk}", provider_token="", currency="XTR", prices=[{"label": t("invoice_title", L), "amount": count}], start_parameter="topup")
        if c.top_ups.filter(status=TopUp.Status.REVIEW).count() >= 3:
            self.remember(c)
            return self.say(c.tg_id, t("too_many", L))
        top_up = TopUp.objects.create(customer=c, method=method, method_name=method.name, amount=amount)
        self.remember(c, step="receipt", top_up=top_up.pk)
        self.say(c.tg_id, t("pay_manual", L, method=f"{method.emoji} <b>{esc(method.name)}</b>", amount=money(amount, L), account=esc(method.account), holder=esc(method.holder) or "–",
                            note=esc(method.note) + "\n\n" if method.note else "", id=top_up.pk))

    def receipt(self, c, message):
        files = message.get("photo") or [message.get("document")]
        if not files[-1]:
            return self.say(c.tg_id, t("need_receipt", c.language))
        pk = c.state.get("top_up")
        self.remember(c)
        if not c.top_ups.filter(pk=pk, status=TopUp.Status.NEW).update(status=TopUp.Status.REVIEW, receipt_id=files[-1]["file_id"]):
            return self.top_up(c)
        top_up = TopUp.objects.get(pk=pk)
        self.say(c.tg_id, t("receipt_sent", c.language, id=pk))
        for owner in Customer.objects.filter(is_owner=True):
            try:
                self.api.call("copyMessage", chat_id=owner.tg_id, from_chat_id=c.tg_id, message_id=message["message_id"], parse_mode="HTML",
                              caption=f"🧾 <b>Top-up #{pk}</b>\n{esc(c.name)} <code>{c.tg_id}</code>\n{esc(top_up.method_name)}: <b>{money(top_up.amount)}</b>\n\nCheck that the money really arrived, then tap.",
                              reply_markup={"inline_keyboard": [[button("✅ Money arrived", f"yes:{pk}"), {**button("❌ Reject", f"no:{pk}"), "style": "danger"}]]})
            except TROUBLE as e:
                log.warning("receipt #%s not passed to owner %s: %s", pk, owner.tg_id, e)

    def check_out(self, query):
        found = re.fullmatch(r"topup:(\d+)", query.get("invoice_payload", ""))
        top_up = found and TopUp.objects.select_related("customer").filter(pk=int(found[1])).first()
        problem = None
        if not top_up or top_up.customer.tg_id != query["from"]["id"] or query["currency"] != "XTR" or top_up.stars != query["total_amount"] or top_up.status != TopUp.Status.NEW:
            problem = "wrong_invoice"
        elif top_up.customer.is_banned or not Settings.get().is_open:
            problem = "closed"
        language = top_up.customer.language if top_up else "uz"
        try:
            self.api.call("answerPreCheckoutQuery", _timeout=8, pre_checkout_query_id=query["id"], ok=problem is None, error_message=t(problem, language) if problem else None)
        except TROUBLE as e:
            log.warning("checkout not confirmed: %s", e)

    def stars_paid(self, message):
        paid = message["successful_payment"]
        found = re.fullmatch(r"topup:(\d+)", paid["invoice_payload"])
        if not found or not TopUp.objects.filter(pk=int(found[1]), stars=paid["total_amount"]).exists():
            log.error("payment %s of %s does not match any top-up", paid["telegram_payment_charge_id"], paid["total_amount"])
            return
        top_up = services.confirm(int(found[1]), paid["telegram_payment_charge_id"])
        if top_up:
            log.info("top-up #%s paid: %s Stars", top_up.pk, top_up.stars)
            self.later(top_up.customer.tg_id, self.announce, top_up)

    def announce(self, top_up):
        c, inviter = top_up.customer, top_up.customer.invited_by
        self.tell(c, "paid", [[button(t("menu_mods", c.language), "mods:0")]], amount=money(top_up.amount, c.language), balance=money(c.balance, c.language))
        if inviter and top_up.referral_bonus:
            self.tell(inviter, "friend_bonus", amount=money(top_up.referral_bonus, inviter.language))
        if top_up.stars:
            self.tell_owners(f"💰 Top-up #{top_up.pk}: {top_up.stars} ⭐ ({money(top_up.amount)}) from {esc(c.name)} <code>{c.tg_id}</code>")

    def decide(self, owner, old, pk, yes):
        if not owner.is_owner:
            return
        top_up = services.confirm(pk) if yes else None
        done = bool(top_up) if yes else services.reject(pk)
        top_up = top_up or TopUp.objects.select_related("customer").filter(pk=pk).first()
        if not top_up:
            return
        if done and yes:
            self.announce(top_up)
        elif done:
            self.tell(top_up.customer, "rejected", id=pk)
        word = {"paid": "✅ Paid", "rejected": "❌ Rejected"}.get(top_up.status, top_up.get_status_display())
        try:
            self.api.call("editMessageCaption", chat_id=owner.tg_id, message_id=old["message_id"], parse_mode="HTML",
                          caption=f"🧾 <b>Top-up #{pk}</b>\n{esc(top_up.customer.name)} <code>{top_up.customer.tg_id}</code>\n{money(top_up.amount)}\n\n<b>{word}</b>")
        except ApiError as e:
            log.warning("receipt message not updated: %s", e)

    # ---------------------------------------------------------------- buying
    def buy(self, c, old, pk, seen):
        L = c.language
        result, order = services.buy(c.pk, pk, seen)
        c.refresh_from_db()
        if result == "ok":
            log.info("order #%s: %s bought %s for %s", order.pk, c.tg_id, order.title, order.price)
            self.deliver(c, order.pk)
            if order.price:
                self.tell_owners(f"🛒 Order #{order.pk}: {esc(order.title)} for {money(order.price)}, {esc(c.name)} <code>{c.tg_id}</code>")
        elif result == "owned":
            self.mod(c, old, pk)
        elif result == "changed":
            self.mod(c, old, pk, t("price_changed", L) + "\n\n")
        elif result == "poor":
            self.show(c, old, t("poor", L, missing=money(seen - c.balance, L)) + "\n" + t("your_balance", L, balance=money(c.balance, L)),
                      [[button(t("add_money", L), "top_up")], [button(t("back", L), f"mod:{pk}")]])
        else:
            self.show(c, old, t("closed", L), [self.row_home(c)])

    def deliver(self, c, order_id):
        order = c.orders.filter(pk=order_id, status=Order.Status.ACTIVE).select_related("mod").first()
        if not order:
            return self.orders(c)
        try:
            if order.mod:
                caption = t("delivered", c.language, mod=esc(order.mod.name), version=esc(order.mod.version), game=esc(order.mod.game))
                file_id = self.send_file(c.tg_id, order.mod, "document", caption)
                Order.objects.filter(pk=order.pk).update(file_id=file_id)
            elif order.file_id:         # the mod was deleted from the shop, but the buyer keeps the version they got
                self.api.call("sendDocument", chat_id=c.tg_id, document=order.file_id, caption=esc(order.title))
            else:
                raise NetworkError("the mod was deleted before it was ever sent")
            return True
        except TROUBLE as e:
            log.warning("order #%s not delivered: %s", order.pk, e)
            self.tell(c, "send_failed", [[button(t("download", c.language), f"get:{order.pk}")]])
            return False

    # ---------------------------------------------------------------- customer messages
    def to_owners(self, c, message):
        text = message.get("text") or message.get("caption") or ""
        self.remember(c)
        ticket = SupportMessage.objects.create(customer=c, text=text or "(picture or file, see Telegram)")
        links = [(o, m) for o, m in self.tell_owners(f"✉️ <b>{esc(c.name)}</b> <code>{c.tg_id}</code>\n<i>Reply to this message to answer.</i>\n\n{esc(text[:3000])}")]
        if "text" not in message:
            for owner, _ in list(links):
                try:
                    links.append((owner, self.api.call("copyMessage", chat_id=owner.tg_id, from_chat_id=c.tg_id, message_id=message["message_id"])["message_id"]))
                except TROUBLE as e:
                    log.warning("file of message #%s not passed on: %s", ticket.pk, e)
        SupportLink.objects.bulk_create([SupportLink(chat=o.tg_id, message_id=m, ticket=ticket) for o, m in links], ignore_conflicts=True)
        self.say(c.tg_id, t("message_sent", c.language))

    def answer(self, owner, message):
        """The owner replied to a customer's message. False when the reply was to something else."""
        link = SupportLink.objects.select_related("ticket__customer").filter(chat=owner.tg_id, message_id=message["reply_to_message"]["message_id"]).first()
        if not link:
            return False
        customer = link.ticket.customer
        try:
            self.say(customer.tg_id, t("answer", customer.language))
            self.api.call("copyMessage", chat_id=customer.tg_id, from_chat_id=owner.tg_id, message_id=message["message_id"])
        except TROUBLE as e:
            self.say(owner.tg_id, f"❌ Not delivered: {esc(str(e))}")
            return True
        SupportMessage.objects.filter(pk=link.ticket_id).update(answer=message.get("text") or message.get("caption") or "(file)", answered_at=timezone.now())
        self.say(owner.tg_id, "✅ Delivered.")
        return True

    def use_promo(self, c, text):
        recent = [x for x in self.tries.get(c.pk, []) if x > time.time() - 600]
        self.remember(c)
        if len(recent) >= 5:
            return self.say(c.tg_id, t("slow_down", c.language))
        self.tries[c.pk] = recent + [time.time()]
        result = services.use_promo(c.pk, text[:40])
        if isinstance(result, int):
            return self.say(c.tg_id, t("promo_ok", c.language, amount=money(result, c.language)), [[button(t("menu_mods", c.language), "mods:0")]])
        self.say(c.tg_id, t(f"promo_{result}", c.language), [[button(t("promo", c.language), "promo")], self.row_home(c)])

    # ---------------------------------------------------------------- taps and messages
    def on_button(self, query):
        old = query.get("message")
        try:
            self.api.call("answerCallbackQuery", callback_query_id=query["id"])
        except TROUBLE:
            pass
        if not old or old["chat"]["type"] != "private":
            return
        c = self.customer(query["from"])
        if c.is_banned:
            return
        if c.state:
            self.remember(c)
        what, *rest = query.get("data", "").split(":")
        numbers = [int(x) for x in rest if re.fullmatch(r"[0-9]{1,12}", x)]
        if what in ("home", "account", "discounts", "settings", "top_up", "contact", "promo"):
            getattr(self, what)(c, old)
        elif what == "lang" and rest and rest[0] in dict(LANGUAGES):
            Customer.objects.filter(pk=c.pk).update(language=rest[0])
            c.language = rest[0]
            self.home(c, old)
        elif what in ("mods", "mobs", "orders", "mob", "mod") and len(numbers) == 1:
            getattr(self, what)(c, old, numbers[0])
        elif what == "pay" and len(numbers) == 1:
            self.ask_amount(c, old, numbers[0])
        elif what == "sum" and len(numbers) == 2:
            self.amount(c, numbers[0], str(numbers[1]))
        elif what == "buy" and len(numbers) == 2:
            self.buy(c, old, *numbers)
        elif what == "get" and len(numbers) == 1:
            self.deliver(c, numbers[0])
        elif what in ("yes", "no") and len(numbers) == 1:
            self.decide(c, old, numbers[0], what == "yes")

    def on_message(self, message):
        text = message.get("text", "")
        command, _, rest = text.partition(" ") if text.startswith("/") else ("", "", "")
        command, rest = command.split("@")[0].lower(), rest.strip()
        inviter = re.fullmatch(r"r([0-9]{1,15})", rest) if command == "/start" else None
        c = self.customer(message["from"], inviter and Customer.objects.filter(tg_id=int(inviter[1])).first())
        if c.is_banned:
            return
        if c.is_owner and "reply_to_message" in message and not command and self.answer(c, message):
            return
        if command == "/start" and rest and secrets.compare_digest(rest.encode(), self.claim.encode()) and not Customer.objects.filter(is_owner=True).exists():
            Customer.objects.filter(pk=c.pk).update(is_owner=True)
            self.say(c.tg_id, "👑 <b>You are the owner of this shop.</b>\nReceipts, sales and customer messages will arrive here. Add and change mods in the admin panel on your computer.")
        page = menu_page(text) or {"/mods": "mods", "/mobs": "mobs", "/orders": "orders", "/account": "account", "/topup": "top_up", "/help": "help", "/support": "contact",
                                   "/paysupport": "contact", "/terms": "terms", "/language": "settings"}.get(command)
        step = c.state.get("step")
        if step and (page or command):
            self.remember(c)
        if page:
            getattr(self, page)(c)
        elif command or not step:
            self.home(c)
        elif step == "amount":
            self.amount(c, c.state.get("method"), text)
        elif step == "receipt":
            self.receipt(c, message)
        elif step == "promo":
            self.use_promo(c, text)
        elif step == "message":
            self.to_owners(c, message)
