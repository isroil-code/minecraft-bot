"""python manage.py test: the whole shop against a pretend Telegram. No real Stars, no token needed."""
import shutil
import tempfile
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from . import services
from .bot import Bot
from .models import (Customer, DiscountLevel, Mob, Mod, Order, PaymentMethod, PromoCode, Settings, SupportMessage, TopUp,
                     Transaction)
from .telegram import ApiError, NetworkError
from .texts import ORDER, TEXTS, t

MEDIA = tempfile.mkdtemp()
PIXEL = bytes.fromhex("47494638396101000100800000000000ffffff21f90401000000002c00000000010001000002024401003b")


class FakeTelegram:
    def __init__(self):
        self.calls, self.fail, self.number = [], {}, 100

    def call(self, method, _timeout=30, _files=None, **params):
        self.calls.append((method, params, _files))
        if method in self.fail:
            raise self.fail[method]
        self.number += 1
        return {"message_id": self.number, "document": {"file_id": f"doc{self.number}"}, "photo": [{"file_id": f"pic{self.number}"}]}

    def of(self, method):
        return [p for m, p, _ in self.calls if m == method]

    def texts(self, to=None):
        return [p.get("text") or p.get("caption") or "" for m, p, _ in self.calls if to is None or p.get("chat_id") == to]


@override_settings(MEDIA_ROOT=MEDIA)
class ShopTest(TestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA, ignore_errors=True)

    def setUp(self):
        self.api = FakeTelegram()
        self.bot = Bot(self.api, "shop_bot")
        self.bot.later = lambda tg_id, job, *args: job(*args)
        for target in ("shop.admin.get_api", "shop.views.get_api"):
            patcher = patch(target, return_value=self.api)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.mod = Mod.objects.create(name="Animals <2030>", price=50000, file=ContentFile(b"jar", "animals.jar"), photo=ContentFile(PIXEL, "a.gif"), about_uz="Tavsif")
        self.mob = Mob.objects.create(name="Cat", mod=self.mod, photo=ContentFile(PIXEL, "c.gif"))
        self.stars = PaymentMethod.objects.create(name="Stars", kind="stars", is_active=True)
        self.card = PaymentMethod.objects.create(name="Click", kind="manual", account="1111", is_active=True)
        self.write(1, "/start")
        self.write(9, "/start " + self.bot.claim)
        self.ali, self.owner = Customer.objects.get(tg_id=1), Customer.objects.get(tg_id=9)
        self.api.calls.clear()

    def write(self, who, text=None, **more):
        self.bot.handle({"message": {"message_id": 5, "from": {"id": who, "first_name": f"U{who}"}, "chat": {"id": who, "type": "private"}, **({"text": text} if text else {}), **more}})

    def tap(self, who, data, old=None):
        self.bot.handle({"callback_query": {"id": "q", "data": data, "from": {"id": who, "first_name": f"U{who}"},
                                            "message": {"message_id": 7, "chat": {"id": who, "type": "private"}, **(old or {"text": "x"})}}})

    def give(self, amount, customer=None):
        services.move((customer or self.ali).pk, amount, Transaction.Kind.MANUAL)

    def balance(self, customer=None):
        return Customer.objects.get(pk=(customer or self.ali).pk).balance

    def pay_stars(self, who=1, amount="15000", charge="c1"):
        self.tap(who, f"pay:{self.stars.pk}")
        self.write(who, amount)
        invoice = self.api.of("sendInvoice")[-1]
        stars = invoice["prices"][0]["amount"]
        self.bot.handle({"pre_checkout_query": {"id": "p", "from": {"id": who}, "currency": "XTR", "total_amount": stars, "invoice_payload": invoice["payload"]}})
        paid = {"currency": "XTR", "total_amount": stars, "invoice_payload": invoice["payload"], "telegram_payment_charge_id": charge}
        self.write(who, successful_payment=paid)
        return paid

    # ------------------------------------------------------------ the look
    def test_menu_is_green_and_every_button_opens_something(self):
        for language in ORDER:
            Customer.objects.filter(pk=self.ali.pk).update(language=language)
            self.write(1, "/start")
            keyboard = self.api.of("sendMessage")[-1]["reply_markup"]
            buttons = [b for row in keyboard["keyboard"] for b in row]
            self.assertEqual([len(buttons), {b["style"] for b in buttons}], [8, {"success"}])
            for b in buttons:
                before = len(self.api.calls)
                self.write(1, b["text"])
                self.assertEqual(len(self.api.calls), before + 1, b)
                self.assertNotIn(TEXTS["welcome"][ORDER.index(language)][:12], self.api.texts()[-1])

    def test_texts_have_the_same_gaps_in_every_language(self):
        import string
        for key, versions in TEXTS.items():
            self.assertEqual(len(versions), 3, key)
            gaps = [sorted(g for _, g, _, _ in string.Formatter().parse(v) if g) for v in versions]
            self.assertTrue(gaps[0] == gaps[1] == gaps[2], key)

    def test_button_data_fits_telegram(self):
        for page in ("mods:0", "mobs:0", f"mod:{self.mod.pk}", f"mob:{self.mob.pk}", "account", "settings", "discounts", "top_up", "orders:0"):
            self.tap(1, page)
        for _, params, _ in self.api.calls:
            for row in (params.get("reply_markup") or {}).get("inline_keyboard", []):
                for b in row:
                    self.assertLessEqual(len(b.get("callback_data", "").encode()), 64)
        self.assertIn("Animals &lt;2030&gt;", " ".join(self.api.texts()))

    def test_long_lists_have_pages(self):
        for i in range(24):
            Mob.objects.create(name=f"M{i}", mod=self.mod)
        for page, count in ((0, 10), (1, 10), (2, 5), (99, 5)):
            self.tap(1, f"mobs:{page}")
            rows = self.api.calls[-1][1]["reply_markup"]["inline_keyboard"]
            self.assertEqual(sum(b.get("callback_data", "").startswith("mob:") for r in rows for b in r), count)

    # ------------------------------------------------------------ buying
    def test_buy_delivers_once_and_charges_once(self):
        self.give(60000)
        for _ in range(3):
            self.tap(1, f"buy:{self.mod.pk}:50000")
        self.assertEqual([self.balance(), Order.objects.count(), len(self.api.of("sendDocument"))], [10000, 1, 1])
        self.tap(1, f"get:{Order.objects.get().pk}")
        first, second = [c for c in self.api.calls if c[0] == "sendDocument"]
        self.assertTrue(first[2])                                   # uploaded the first time
        self.assertEqual(second[1]["document"][:3], "doc")          # Telegram's copy afterwards
        self.assertTrue(any("Order #" in x for x in self.api.texts(9)))

    def test_cannot_buy_without_money_or_at_an_old_price(self):
        self.tap(1, f"buy:{self.mod.pk}:50000")
        self.give(60000)
        self.tap(1, f"buy:{self.mod.pk}:1")
        Settings.objects.update_or_create(pk=1, defaults={"is_open": False})
        self.tap(1, f"buy:{self.mod.pk}:50000")
        self.assertEqual([self.balance(), Order.objects.count()], [60000, 0])

    def test_file_of_someone_else_is_not_sent(self):
        self.give(50000)
        self.tap(1, f"buy:{self.mod.pk}:50000")
        self.write(2, "/start")
        self.api.calls.clear()
        self.tap(2, f"get:{Order.objects.get().pk}")
        self.assertFalse(self.api.of("sendDocument"))

    def test_failed_sending_keeps_the_order(self):
        self.give(50000)
        self.api.fail["sendDocument"] = NetworkError("x")
        self.tap(1, f"buy:{self.mod.pk}:50000")
        self.assertIn(t("send_failed", "uz"), self.api.texts(1))
        self.api.fail.clear()
        self.tap(1, f"get:{Order.objects.get().pk}")
        self.assertEqual(len(self.api.of("sendDocument")), 2)

    def test_free_mod(self):
        Mod.objects.update(price=0)
        self.tap(1, f"buy:{self.mod.pk}:0")
        self.assertEqual([self.balance(), Transaction.objects.count(), len(self.api.of("sendDocument"))], [0, 0, 1])

    def test_new_file_is_uploaded_again_and_deleted_mod_stays_with_the_buyer(self):
        self.give(50000)
        self.tap(1, f"buy:{self.mod.pk}:50000")
        mod = Mod.objects.get()
        mod.file = ContentFile(b"new", "animals-2.jar")
        mod.save()
        self.tap(1, f"get:{Order.objects.get().pk}")
        self.assertTrue([c for c in self.api.calls if c[0] == "sendDocument"][-1][2])
        mod.delete()
        self.tap(1, f"get:{Order.objects.get().pk}")
        self.assertEqual(self.api.of("sendDocument")[-1]["document"], Order.objects.get().file_id)

    def test_discount(self):
        DiscountLevel.objects.create(name="Gold", deposited=100000, percent=10)
        Customer.objects.filter(pk=self.ali.pk).update(deposited=100000, balance=45000)
        self.tap(1, f"buy:{self.mod.pk}:45000")
        self.assertEqual([self.balance(), Order.objects.get().price], [0, 45000])

    # ------------------------------------------------------------ Stars
    def test_stars_payment_is_added_once(self):
        paid = self.pay_stars(amount="15 100 so'm")
        self.assertEqual([paid["total_amount"], self.balance()], [101, 15150])
        self.assertTrue(self.api.of("answerPreCheckoutQuery")[-1]["ok"])
        self.write(1, successful_payment=paid)                      # Telegram repeats an update
        self.assertEqual(self.balance(), 15150)
        self.assertEqual(Customer.objects.get(pk=self.ali.pk).deposited, 15150)

    def test_someone_elses_or_used_invoice_is_refused(self):
        paid = self.pay_stars()
        for who in (2, 1):
            self.bot.handle({"pre_checkout_query": {"id": "p", "from": {"id": who}, "currency": "XTR", "total_amount": 100, "invoice_payload": paid["invoice_payload"]}})
            self.assertFalse(self.api.of("answerPreCheckoutQuery")[-1]["ok"])

    def test_bad_amounts(self):
        for text in ("abc", "-5000", "4999", "99999999999", "1.5e9", "٥٠٠٠"):
            self.tap(1, f"pay:{self.stars.pk}")
            self.write(1, text)
        self.assertEqual([TopUp.objects.count(), len(self.api.of("sendInvoice"))], [0, 0])

    def test_database_failure_reaches_the_caller_so_the_payment_is_retried(self):
        with patch("shop.services.confirm", side_effect=RuntimeError), self.assertRaises(RuntimeError):
            self.pay_stars()

    def test_stars_refund(self):
        self.pay_stars()
        top_up = TopUp.objects.get()
        self.api.fail["refundStarPayment"] = NetworkError("x")
        with self.assertRaises(NetworkError):
            services.refund(top_up.pk, self.api)
        self.assertEqual([self.balance(), TopUp.objects.get().status], [0, "refunding"])
        self.api.fail["refundStarPayment"] = ApiError(400, "Bad Request: CHARGE_ALREADY_REFUNDED")
        services.refund(top_up.pk, self.api)
        self.assertEqual([self.balance(), TopUp.objects.get().status], [0, "refunded"])
        with self.assertRaises(services.ShopError):
            services.refund(top_up.pk, self.api)

    def test_spent_money_is_not_refunded(self):
        self.pay_stars(amount="50100")
        self.tap(1, f"buy:{self.mod.pk}:50000")
        with self.assertRaises(services.ShopError):
            services.refund(TopUp.objects.get().pk, self.api)
        self.assertFalse(self.api.of("refundStarPayment"))
        services.return_order(Order.objects.get().pk)
        services.refund(TopUp.objects.get().pk, self.api)
        self.assertEqual(self.balance(), 0)

    # ------------------------------------------------------------ transfers
    def send_receipt(self, amount="20000"):
        self.tap(1, f"pay:{self.card.pk}")
        self.write(1, amount)
        self.write(1, "done")                                       # words are not a receipt
        self.write(1, photo=[{"file_id": "small"}, {"file_id": "big"}])
        return TopUp.objects.first()

    def test_transfer_needs_the_owner(self):
        top_up = self.send_receipt()
        self.assertEqual([top_up.status, top_up.receipt_id, self.balance()], ["review", "big", 0])
        self.assertEqual(self.api.of("copyMessage")[-1]["chat_id"], 9)
        self.tap(1, f"yes:{top_up.pk}", {"photo": []})              # a customer cannot approve
        self.assertEqual(self.balance(), 0)
        for _ in range(2):
            self.tap(9, f"yes:{top_up.pk}", {"photo": []})
        self.tap(9, f"no:{top_up.pk}", {"photo": []})
        self.assertEqual([self.balance(), TopUp.objects.get().status], [20000, "paid"])

    def test_rejected_transfer(self):
        top_up = self.send_receipt()
        self.tap(9, f"no:{top_up.pk}", {"photo": []})
        self.assertEqual([self.balance(), TopUp.objects.get().status], [0, "rejected"])
        self.assertTrue(any(x.startswith("❌ #") for x in self.api.texts(1)))

    # ------------------------------------------------------------ extras
    def test_referral(self):
        self.write(3, "/start r1")
        self.write(1, "/start r3")                                  # an existing customer cannot be claimed
        friend = Customer.objects.get(tg_id=3)
        self.assertEqual([friend.invited_by, Customer.objects.get(tg_id=1).invited_by], [self.ali, None])
        self.pay_stars(who=3, amount="30000")
        self.assertEqual([self.balance(friend), self.balance()], [30000, 1500])
        services.refund(TopUp.objects.get().pk, self.api)
        self.assertEqual([self.balance(friend), self.balance()], [0, 0])

    def test_promo(self):
        PromoCode.objects.create(code="hello", bonus=3000, max_uses=1)
        for who, text in ((1, " Hello "), (1, "HELLO"), (2, "hello"), (2, "nope")):
            self.tap(who, "promo")
            self.write(who, text)
        self.assertEqual([self.balance(), Customer.objects.get(tg_id=2).balance], [3000, 0])
        for _ in range(6):
            self.tap(2, "promo")
            self.write(2, "guess")
        self.assertEqual(self.api.texts(2)[-1], t("slow_down", "uz"))

    def test_support_round_trip(self):
        self.write(1, t("menu_contact", "uz"))
        self.write(1, "Help <me>")
        to_owner = next(p for p in self.api.of("sendMessage") if p["chat_id"] == 9)
        self.assertIn("Help &lt;me&gt;", to_owner["text"])
        self.write(9, "Sure", reply_to_message={"message_id": self.api.number - 1})
        self.assertEqual(self.api.of("copyMessage")[-1]["chat_id"], 1)
        self.assertEqual(SupportMessage.objects.get().answer, "Sure")

    def test_only_one_owner_claim(self):
        self.write(1, "/start " + self.bot.claim)
        self.assertFalse(Customer.objects.get(tg_id=1).is_owner)

    def test_blocked_customer_gets_silence(self):
        Customer.objects.filter(pk=self.ali.pk).update(is_banned=True)
        self.write(1, "/start")
        self.tap(1, "mods:0")
        self.assertFalse(self.api.of("sendMessage") + self.api.of("editMessageText"))

    def test_balance_always_matches_the_history(self):
        self.pay_stars(amount="60000")
        self.tap(1, f"buy:{self.mod.pk}:50000")
        services.return_order(Order.objects.get().pk)
        services.refund(TopUp.objects.get().pk, self.api)
        for c in Customer.objects.all():
            self.assertEqual(c.balance, sum(c.transactions.values_list("amount", flat=True)))

    # ------------------------------------------------------------ admin panel
    def sign_in(self):
        self.client.force_login(get_user_model().objects.create_superuser("boss", password="x"))

    def post(self, name, data, *args):
        answer = self.client.post(reverse(f"admin:shop_{name}", args=args), data)
        if answer.status_code == 200:
            self.fail(answer.context["errors"] if "errors" in answer.context else answer.content[:500])
        return answer

    def test_every_admin_page_opens(self):
        self.give(50000)
        self.tap(1, f"buy:{self.mod.pk}:50000")
        self.send_receipt()
        self.tap(1, "contact")
        self.write(1, "hi")
        self.sign_in()
        self.assertContains(self.client.get("/admin/"), "Receipts to check")
        from django.contrib import admin as site
        for model, page in site.site._registry.items():
            if model._meta.app_label != "shop":
                continue
            name = f"admin:shop_{model._meta.model_name}"
            self.assertEqual(self.client.get(reverse(name + "_changelist"), {"q": "1"} if page.search_fields else {}).status_code, 200, model)
            item = model.objects.first()
            if item:
                self.assertEqual(self.client.get(reverse(name + "_change", args=[item.pk])).status_code, 200, model)
            if model not in (Customer, TopUp, Order, SupportMessage, Settings):
                self.assertEqual(self.client.get(reverse(name + "_add")).status_code, 200, model)

    def test_admin_adds_and_deletes_a_mod(self):
        self.sign_in()
        empty = {"mobs-TOTAL_FORMS": 0, "mobs-INITIAL_FORMS": 0}
        data = {"name": "New", "version": "1", "price": 100, "is_active": "on", "game": "MC", "position": 5, **empty}
        self.post("mod_add", {**data, "file": SimpleUploadedFile("new.jar", b"x"), "photo": SimpleUploadedFile("p.gif", PIXEL)})
        new = Mod.objects.get(name="New")
        self.tap(1, "mods:0")
        self.assertIn("New", str(self.api.calls[-1][1]["reply_markup"]))
        bad = self.client.post(reverse("admin:shop_mod_add"), {**data, "file": SimpleUploadedFile("virus.exe", b"x")})
        self.assertContains(bad, "Choose a .jar")
        self.post("mod_delete", {"post": "yes"}, new.pk)
        self.tap(1, "mods:0")
        self.assertNotIn("New", str(self.api.calls[-1][1]["reply_markup"]))

    def test_admin_changes_balance_and_approves(self):
        self.sign_in()
        self.post("transaction_add", {"customer": self.ali.pk, "amount": 7000, "note": "gift"})
        self.assertEqual([self.balance(), Transaction.objects.get().kind], [7000, "manual"])
        self.assertContains(self.client.post(reverse("admin:shop_transaction_add"), {"customer": self.ali.pk, "amount": -8000}), "The balance is only")
        top_up = self.send_receipt()
        self.post("topup_changelist", {"action": "approve", "_selected_action": [top_up.pk]})
        self.assertEqual(self.balance(), 27000)
        self.post("customer_change", {"language": "ru", "is_banned": "on"}, self.ali.pk)
        self.assertEqual([self.balance(), Customer.objects.get(tg_id=1).language], [27000, "ru"])

    def test_admin_answers_a_customer(self):
        self.tap(1, "contact")
        self.write(1, "hi")
        self.sign_in()
        self.post("supportmessage_change", {"answer": "Hello <b>"}, SupportMessage.objects.get().pk)
        self.assertIn("Hello &lt;b&gt;", self.api.texts(1)[-1])
        self.assertTrue(SupportMessage.objects.get().answered_at)

    def test_files_are_private(self):
        url = "/files/" + self.mod.file.name
        self.assertEqual(self.client.get(url).status_code, 302)
        self.sign_in()
        self.assertEqual(self.client.get(url).status_code, 200)
        self.assertIn(self.client.get("/files/../config/settings.py").status_code, (400, 404))

    def test_transfer_method_needs_an_account(self):
        self.sign_in()
        data = {"name": "Payme", "kind": "manual", "is_active": "on", "position": 1}
        self.assertContains(self.client.post(reverse("admin:shop_paymentmethod_add"), data), "Customers need a card")
