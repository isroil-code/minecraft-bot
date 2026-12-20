"""Everything that moves money. The bot and the admin panel both go through here."""
from django.db import transaction
from django.utils import timezone

from .models import Customer, DiscountLevel, Mod, Order, PromoCode, Settings, TopUp, Transaction
from .telegram import ApiError

Kind, Status = Transaction.Kind, TopUp.Status


class NotEnough(Exception):
    pass


class ShopError(Exception):
    """A reason to show to the owner."""


@transaction.atomic
def move(customer_id, amount, kind, note="", allow_negative=False):
    customer = Customer.objects.select_for_update().get(pk=customer_id)
    balance = customer.balance + amount
    if amount < 0 and balance < 0 and not allow_negative:
        raise NotEnough
    Customer.objects.filter(pk=customer_id).update(balance=balance)
    return Transaction.objects.create(customer=customer, amount=amount, balance_after=balance, kind=kind, note=note)


# ---------------------------------------------------------------- discounts and buying
def discount(customer):
    level = DiscountLevel.objects.filter(deposited__lte=customer.deposited).order_by("-percent").first()
    return level.percent if level else 0


def price_for(mod, customer):
    return mod.price * (100 - discount(customer)) // 100


def owned(customer):
    return set(customer.orders.filter(status=Order.Status.ACTIVE, mod__isnull=False).values_list("mod_id", flat=True))


@transaction.atomic
def buy(customer_id, mod_id, seen_price):
    """Returns (result, order). The customer pays only the price that was on the button."""
    customer = Customer.objects.select_for_update().get(pk=customer_id)
    mod = Mod.objects.filter(pk=mod_id, is_active=True).first()
    if not mod or not Settings.get().is_open:
        return "closed", None
    bought = customer.orders.filter(mod=mod, status=Order.Status.ACTIVE).first()
    if bought:
        return "owned", bought
    price = price_for(mod, customer)
    if price != seen_price:
        return "changed", None
    if customer.balance < price:
        return "poor", None
    order = Order.objects.create(customer=customer, mod=mod, title=mod.name, price=price)
    if price:
        move(customer.pk, -price, Kind.PURCHASE, f"Order #{order.pk}: {mod.name}")
    return "ok", order


@transaction.atomic
def return_order(order_id):
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status != Order.Status.ACTIVE:
        raise ShopError(f"Order #{order.pk} was already returned.")
    order.status = Order.Status.RETURNED
    order.save()
    if order.price:
        move(order.customer_id, order.price, Kind.RETURN, f"Order #{order.pk}: {order.title}")
    return order


# ---------------------------------------------------------------- top-ups
@transaction.atomic
def confirm(top_up_id, charge_id=None):
    """Adds the money once. Returns the top-up, or None when it was already handled."""
    top_up = TopUp.objects.select_for_update().select_related("customer__invited_by").get(pk=top_up_id)
    expected = (Status.NEW, Status.REVIEW, Status.REJECTED) if charge_id else (Status.REVIEW,)
    if top_up.status not in expected or (charge_id and TopUp.objects.filter(charge_id=charge_id).exists()):
        return None
    customer, inviter = top_up.customer, top_up.customer.invited_by
    move(customer.pk, top_up.amount, Kind.TOP_UP, f"Top-up #{top_up.pk}: {top_up.method_name}")
    customer.refresh_from_db()
    Customer.objects.filter(pk=customer.pk).update(deposited=customer.deposited + top_up.amount)
    if inviter and not inviter.is_banned:
        top_up.referral_bonus = top_up.amount * Settings.get().referral_percent // 100
        if top_up.referral_bonus:
            move(inviter.pk, top_up.referral_bonus, Kind.REFERRAL, f"Top-up #{top_up.pk} of a friend")
    top_up.status, top_up.charge_id, top_up.paid_at = Status.PAID, charge_id, timezone.now()
    top_up.save()
    top_up.customer.refresh_from_db()
    return top_up


def reject(top_up_id):
    return bool(TopUp.objects.filter(pk=top_up_id, status=Status.REVIEW).update(status=Status.REJECTED))


@transaction.atomic
def _take_back(top_up, status, allow_negative=False):
    move(top_up.customer_id, -top_up.amount, Kind.REFUND, f"Top-up #{top_up.pk}", allow_negative)
    customer = Customer.objects.get(pk=top_up.customer_id)
    Customer.objects.filter(pk=customer.pk).update(deposited=max(0, customer.deposited - top_up.amount))
    inviter = customer.invited_by
    if inviter and top_up.referral_bonus:
        move(inviter.pk, -top_up.referral_bonus, Kind.REFUND, f"Bonus for top-up #{top_up.pk}", allow_negative=True)
    TopUp.objects.filter(pk=top_up.pk).update(status=status)


def refund(top_up_id, api):
    """Stars go back through Telegram. For a transfer the owner sends the money back, then marks it here."""
    with transaction.atomic():
        top_up = TopUp.objects.select_for_update().get(pk=top_up_id)
        if top_up.status not in (Status.PAID, Status.REFUNDING):
            raise ShopError(f"Top-up #{top_up.pk} is not a paid one.")
        if top_up.status == Status.PAID:
            try:
                _take_back(top_up, Status.REFUNDING if top_up.charge_id else Status.REFUNDED)
            except NotEnough:
                raise ShopError(f"Top-up #{top_up.pk}: the customer has already spent this money. Return an order first.") from None
    if not top_up.charge_id:
        return
    try:     # no answer at all raises NetworkError and leaves "being refunded": running the refund again finishes it
        api.call("refundStarPayment", user_id=top_up.customer.tg_id, telegram_payment_charge_id=top_up.charge_id)
    except ApiError as e:
        if "ALREADY_REFUNDED" not in e.text:
            raise ShopError(f"Top-up #{top_up.pk}: Telegram refused ({e.text}). The money is off the balance; try again later, or add it back under Balance changes.") from None
    TopUp.objects.filter(pk=top_up.pk).update(status=Status.REFUNDED)


@transaction.atomic
def refunded_outside(charge_id):
    """Telegram says these Stars went back to the customer."""
    top_up = TopUp.objects.select_for_update().filter(charge_id=charge_id).first()
    if top_up and top_up.status == Status.PAID:
        _take_back(top_up, Status.REFUNDED, allow_negative=True)
    elif top_up:
        TopUp.objects.filter(pk=top_up.pk).update(status=Status.REFUNDED)


@transaction.atomic
def use_promo(customer_id, code):
    """Returns the bonus, or the reason why not: 'used' or 'bad'."""
    promo = PromoCode.objects.select_for_update().filter(code=code.strip().upper(), is_active=True).first()
    if not promo or (promo.expires_at and promo.expires_at < timezone.now()):
        return "bad"
    if promo.used_by.filter(pk=customer_id).exists():
        return "used"
    if promo.used_by.count() >= promo.max_uses:
        return "bad"
    promo.used_by.add(customer_id)
    move(customer_id, promo.bonus, Kind.PROMO, promo.code)
    return promo.bonus
