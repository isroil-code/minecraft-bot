from django.contrib import admin, messages
from django.contrib.auth.models import Group
from django.urls import reverse
from django.utils import timezone
from django.utils.html import escape, format_html

from . import services
from .bot import Bot
from .models import (Customer, DiscountLevel, Mob, Mod, Order, PaymentMethod, PromoCode, Settings, SupportMessage, TopUp,
                     Transaction)
from .telegram import ApiError, NetworkError, get_api
from .texts import money, t

admin.site.unregister(Group)


def picture(size):
    @admin.display(description="picture")
    def show(self, item):
        return format_html('<img src="{}" style="height:{}px;border-radius:6px">', item.photo.url, size) if item.photo else "–"
    return show


class LogOnly(admin.ModelAdmin):
    """History: to look at, not to edit or delete."""
    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class MobInline(admin.StackedInline):
    model = Mob
    extra = 0
    fields = ["name", "photo", "position", "about_uz", "about_en", "about_ru"]
    classes = ["collapse"]


@admin.register(Mod)
class ModAdmin(admin.ModelAdmin):
    small, large = picture(40), picture(220)
    list_display = ["small", "name", "version", "price", "is_active", "position", "sold"]
    list_display_links = ["small", "name"]
    list_editable = ["price", "is_active", "position"]
    search_fields = ["name"]
    readonly_fields = ["large"]
    fields = ["name", "version", "price", "is_active", "file", "photo", "large", "game", "about_uz", "about_en", "about_ru", "position"]
    inlines = [MobInline]

    @admin.display(description="sold")
    def sold(self, mod):
        return mod.orders.filter(status=Order.Status.ACTIVE).count()


@admin.register(Mob)
class MobAdmin(admin.ModelAdmin):
    small, large = picture(40), picture(220)
    list_display = ["small", "name", "mod", "position"]
    list_display_links = ["small", "name"]
    list_editable = ["position"]
    list_filter = ["mod"]
    search_fields = ["name"]
    readonly_fields = ["large"]
    fields = ["name", "mod", "photo", "large", "about_uz", "about_en", "about_ru", "position"]


@admin.register(PaymentMethod)
class PaymentMethodAdmin(admin.ModelAdmin):
    list_display = ["name", "emoji", "kind", "account", "is_active", "position"]
    list_editable = ["position"]


@admin.register(DiscountLevel)
class DiscountLevelAdmin(admin.ModelAdmin):
    list_display = ["name", "deposited", "percent"]


@admin.register(PromoCode)
class PromoCodeAdmin(admin.ModelAdmin):
    list_display = ["code", "bonus", "used", "max_uses", "expires_at", "is_active"]
    list_editable = ["is_active"]

    @admin.display(description="used")
    def used(self, promo):
        return promo.used_by.count()


@admin.register(Settings)
class SettingsAdmin(admin.ModelAdmin):
    def has_add_permission(self, request):
        return not Settings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Customer)
class CustomerAdmin(LogOnly):
    list_display = ["tg_id", "name", "username", "balance", "deposited", "is_owner", "is_banned", "created_at"]
    list_filter = ["is_banned", "is_owner", "language"]
    search_fields = ["tg_id", "name", "username"]
    readonly_fields = ["tg_id", "name", "username", "balance", "deposited", "invited_by", "created_at", "seen_at", "links"]
    actions = ["block", "unblock"]

    def save_model(self, request, obj, form, change):
        obj.save(update_fields=form.changed_data or ["is_banned"])       # never writes back an old balance

    @admin.display(description="history")
    def links(self, c):
        pages = [("orders", "order"), ("top-ups", "topup"), ("balance changes", "transaction")]
        add = format_html('<a href="{}?customer={}">change the balance</a>', reverse("admin:shop_transaction_add"), c.pk)
        return format_html(" · ".join(["{}"] * 4), *[format_html('<a href="{}?customer__id__exact={}">{}</a>', reverse(f"admin:shop_{m}_changelist"), c.pk, n) for n, m in pages], add)

    @admin.action(description="Block")
    def block(self, request, queryset):
        queryset.update(is_banned=True)

    @admin.action(description="Unblock")
    def unblock(self, request, queryset):
        queryset.update(is_banned=False)


@admin.register(TopUp)
class TopUpAdmin(LogOnly):
    list_display = ["id", "customer", "method_name", "amount", "stars", "status", "receipt", "created_at"]
    list_filter = ["status", "method_name", "created_at"]
    search_fields = ["id", "customer__tg_id", "customer__name", "charge_id"]
    list_select_related = ["customer"]
    actions = ["approve", "reject", "refund"]

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request)

    @admin.display(description="receipt")
    def receipt(self, top_up):
        return format_html('<a href="{}" target="_blank">open</a>', reverse("receipt", args=[top_up.pk])) if top_up.receipt_id else "–"

    @admin.action(description="Approve: the money arrived")
    def approve(self, request, queryset):
        bot, done = Bot(get_api()), 0
        for pk in queryset.filter(status=TopUp.Status.REVIEW).values_list("pk", flat=True):
            top_up = services.confirm(pk)
            if top_up:
                done += 1
                bot.announce(top_up)
        self.message_user(request, f"Approved: {done}. Only top-ups that were waiting for you can be approved.")

    @admin.action(description="Reject: no money arrived")
    def reject(self, request, queryset):
        bot, done = Bot(get_api()), 0
        for top_up in queryset.select_related("customer"):
            if services.reject(top_up.pk):
                done += 1
                bot.tell(top_up.customer, "rejected", id=top_up.pk)
        self.message_user(request, f"Rejected: {done}.")

    @admin.action(description="Refund: give the money back")
    def refund(self, request, queryset):
        for top_up in queryset:
            try:
                services.refund(top_up.pk, get_api())
                note = "Stars returned." if top_up.charge_id else "taken off the balance. Send the transfer back yourself."
                self.message_user(request, f"Top-up #{top_up.pk}: {note}")
            except services.ShopError as e:
                self.message_user(request, str(e), messages.ERROR)
            except NetworkError:
                self.message_user(request, f"Top-up #{top_up.pk}: Telegram didn't answer. Run Refund again to finish it.", messages.ERROR)


@admin.register(Order)
class OrderAdmin(LogOnly):
    list_display = ["id", "customer", "title", "price", "status", "created_at"]
    list_filter = ["status", "mod", "created_at"]
    search_fields = ["id", "customer__tg_id", "customer__name", "title"]
    list_select_related = ["customer"]
    actions = ["send_again", "give_back"]

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request)

    @admin.action(description="Send the file again")
    def send_again(self, request, queryset):
        bot = Bot(get_api())
        for order in queryset.filter(status=Order.Status.ACTIVE).select_related("customer"):
            ok = bot.deliver(order.customer, order.pk)
            self.message_user(request, f"Order #{order.pk}: {'sent' if ok else 'not delivered, see data/bot.log'}.", messages.SUCCESS if ok else messages.ERROR)

    @admin.action(description="Take the mod back and return the money to the balance")
    def give_back(self, request, queryset):
        for pk in queryset.values_list("pk", flat=True):
            try:
                services.return_order(pk)
                self.message_user(request, f"Order #{pk}: money returned to the balance.")
            except services.ShopError as e:
                self.message_user(request, str(e), messages.ERROR)


@admin.register(Transaction)
class TransactionAdmin(admin.ModelAdmin):
    """Adding one here is how the owner changes a balance by hand."""
    list_display = ["created_at", "customer", "amount", "balance_after", "kind", "note"]
    list_filter = ["kind", "created_at"]
    search_fields = ["customer__tg_id", "customer__name", "note"]
    list_select_related = ["customer"]
    fields = ["customer", "amount", "note"]
    autocomplete_fields = ["customer"]

    def has_change_permission(self, request, obj=None):
        return obj is None and super().has_change_permission(request)

    def has_delete_permission(self, request, obj=None):
        return False

    def get_form(self, request, obj=None, **kwargs):
        form = super().get_form(request, obj, **kwargs)

        class Checked(form):
            def clean(self):
                data = super().clean()
                if data.get("customer") and data.get("amount") is not None:
                    if not data["amount"]:
                        self.add_error("amount", "Type how much to add, or a minus amount to take away.")
                    elif data["customer"].balance + data["amount"] < 0:
                        self.add_error("amount", f"The balance is only {money(data['customer'].balance)}.")
                return data
        return Checked

    def save_model(self, request, obj, form, change):
        saved = services.move(obj.customer_id, obj.amount, Transaction.Kind.MANUAL, obj.note, allow_negative=True)
        obj.pk, obj.balance_after, obj.kind, obj.created_at = saved.pk, saved.balance_after, saved.kind, saved.created_at
        obj._state.adding = False


@admin.register(SupportMessage)
class SupportMessageAdmin(LogOnly):
    list_display = ["id", "customer", "short", "created_at", "answered_at"]
    list_filter = [("answered_at", admin.EmptyFieldListFilter)]
    search_fields = ["customer__tg_id", "customer__name", "text"]
    readonly_fields = ["customer", "text", "created_at", "answered_at"]
    fields = ["customer", "created_at", "text", "answer", "answered_at"]

    @admin.display(description="message")
    def short(self, message):
        return message.text[:80]

    def save_model(self, request, obj, form, change):
        if "answer" not in form.changed_data or not obj.answer.strip():
            return
        try:
            Bot(get_api()).say(obj.customer.tg_id, f"{t('answer', obj.customer.language)}\n\n{escape(obj.answer)}")
        except (ApiError, NetworkError) as e:
            return self.message_user(request, f"Not delivered, nothing saved: {e}", messages.ERROR)
        obj.answered_at = timezone.now()
        obj.save()
        self.message_user(request, "The answer was sent to the customer.")
