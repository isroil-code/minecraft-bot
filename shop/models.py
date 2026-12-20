from pathlib import Path

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

LANGUAGES = [("uz", "O'zbekcha"), ("en", "English"), ("ru", "Русский")]
TELEGRAM_FILE_LIMIT = 50 * 1024 * 1024
TELEGRAM_PHOTO_LIMIT = 10 * 1024 * 1024


def check_mod_file(file):
    if Path(file.name).suffix.lower() not in (".jar", ".zip", ".mcaddon", ".mcpack"):
        raise ValidationError("Choose a .jar, .zip, .mcaddon or .mcpack file.")
    if file.size > TELEGRAM_FILE_LIMIT:
        raise ValidationError("Telegram bots can send files up to 50 MB.")


def check_photo(file):
    if file.size > TELEGRAM_PHOTO_LIMIT:
        raise ValidationError("Telegram takes pictures up to 10 MB.")


class Settings(models.Model):
    """One row with everything the owner can tune."""
    shop_name = models.CharField(max_length=60, default="Meme Mobs")
    is_open = models.BooleanField("shop is open", default=True, help_text="Off: nobody can top up or buy. Downloads of bought mods still work.")
    star_rate = models.PositiveIntegerField("so'm for 1 Telegram Star", default=150, validators=[MinValueValidator(1)])
    min_top_up = models.PositiveIntegerField("smallest top-up, so'm", default=5000, validators=[MinValueValidator(1)])
    referral_percent = models.PositiveSmallIntegerField("referral bonus, %", default=5, validators=[MaxValueValidator(50)],
                                                        help_text="Share of every top-up that goes to the person who invited the customer. 0 = off.")
    terms = models.TextField("shop terms", blank=True)

    class Meta:
        verbose_name = verbose_name_plural = "shop settings"

    def __str__(self):
        return "Shop settings"

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @classmethod
    def get(cls):
        return cls.objects.get_or_create(pk=1)[0]


class Customer(models.Model):
    tg_id = models.BigIntegerField("Telegram ID", unique=True)
    name = models.CharField(max_length=130, blank=True)
    username = models.CharField(max_length=40, blank=True)
    language = models.CharField(max_length=2, choices=LANGUAGES, default="uz")
    balance = models.BigIntegerField("balance, so'm", default=0)
    deposited = models.BigIntegerField("topped up in total, so'm", default=0)
    invited_by = models.ForeignKey("self", models.SET_NULL, null=True, blank=True, related_name="invited")
    is_owner = models.BooleanField("shop owner", default=False, help_text="Gets receipts, sales and customer messages in Telegram, and can approve top-ups.")
    is_banned = models.BooleanField("blocked", default=False)
    state = models.JSONField(default=dict, blank=True, editable=False)
    created_at = models.DateTimeField("joined", auto_now_add=True)
    seen_at = models.DateTimeField("last seen", auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name or 'Customer'} ({self.tg_id})"


class Described(models.Model):
    about_uz = models.TextField("description (Uzbek)", blank=True, max_length=600)
    about_en = models.TextField("description (English)", blank=True, max_length=600)
    about_ru = models.TextField("description (Russian)", blank=True, max_length=600)

    class Meta:
        abstract = True

    def about(self, language):
        return getattr(self, f"about_{language}") or self.about_uz or self.about_en or self.about_ru


class Uploaded(models.Model):
    """Remembers Telegram's own copy of a file, and forgets it when the file is replaced."""
    photo = models.ImageField(upload_to="photos/", blank=True, validators=[check_photo])
    photo_id = models.CharField(max_length=200, blank=True, editable=False)

    copies = {"photo": "photo_id"}

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        old = type(self).objects.filter(pk=self.pk).first() if self.pk else None
        if old and not kwargs.get("update_fields"):
            for field, copy in self.copies.items():
                if getattr(old, field) != getattr(self, field):
                    setattr(self, copy, "")
        super().save(*args, **kwargs)


class Mod(Uploaded, Described):
    name = models.CharField(max_length=80)
    version = models.CharField("mod version", max_length=20, default="1.0.0")
    game = models.CharField("works with", max_length=60, default="Minecraft Java 1.20.1 + Forge 47")
    price = models.PositiveIntegerField("price, so'm", help_text="0 = free", validators=[MaxValueValidator(100_000_000)])
    file = models.FileField("mod file", upload_to="mods/", validators=[check_mod_file])
    file_id = models.CharField(max_length=200, blank=True, editable=False)
    is_active = models.BooleanField("on sale", default=True, help_text="Off: hidden from the shop. People who bought it can still download it.")
    position = models.PositiveSmallIntegerField("order in the list", default=0)
    created_at = models.DateTimeField("added", auto_now_add=True)

    copies = {"photo": "photo_id", "file": "file_id"}

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name


class Mob(Uploaded, Described):
    name = models.CharField(max_length=80)
    mod = models.ForeignKey(Mod, models.CASCADE, related_name="mobs")
    position = models.PositiveSmallIntegerField("order in the list", default=0)

    class Meta:
        ordering = ["mod__position", "position", "id"]

    def __str__(self):
        return self.name


class PaymentMethod(models.Model):
    STARS, MANUAL = "stars", "manual"
    name = models.CharField(max_length=40)
    emoji = models.CharField(max_length=8, blank=True, default="💳")
    kind = models.CharField(max_length=10, choices=[(STARS, "Telegram Stars (automatic)"), (MANUAL, "Transfer, approved by you")], default=MANUAL)
    account = models.CharField("card or account number", max_length=80, blank=True)
    holder = models.CharField("name on the card", max_length=80, blank=True)
    note = models.CharField("extra instruction", max_length=300, blank=True)
    is_active = models.BooleanField("shown to customers", default=False)
    position = models.PositiveSmallIntegerField("order in the list", default=0)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return self.name

    def clean(self):
        if self.is_active and self.kind == self.MANUAL and not self.account:
            raise ValidationError({"account": "Customers need a card or account number to pay to."})


class TopUp(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "not paid yet"
        REVIEW = "review", "waiting for you"
        PAID = "paid", "paid"
        REJECTED = "rejected", "rejected"
        REFUNDING = "refunding", "being refunded"
        REFUNDED = "refunded", "refunded"

    customer = models.ForeignKey(Customer, models.PROTECT, related_name="top_ups")
    method = models.ForeignKey(PaymentMethod, models.SET_NULL, null=True, blank=True)
    method_name = models.CharField("paid with", max_length=40)
    amount = models.PositiveIntegerField("amount, so'm")
    stars = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW)
    charge_id = models.CharField("Telegram payment ID", max_length=200, null=True, blank=True, unique=True)
    receipt_id = models.CharField(max_length=200, blank=True, editable=False)
    referral_bonus = models.PositiveIntegerField("bonus paid to the inviter, so'm", default=0)
    created_at = models.DateTimeField("started", auto_now_add=True)
    paid_at = models.DateTimeField("paid", null=True, blank=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "top-up"

    def __str__(self):
        return f"Top-up #{self.pk}"


class Order(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "bought"
        RETURNED = "returned", "money returned"

    customer = models.ForeignKey(Customer, models.PROTECT, related_name="orders")
    mod = models.ForeignKey(Mod, models.SET_NULL, null=True, blank=True, related_name="orders")
    title = models.CharField("mod name", max_length=80)
    price = models.PositiveIntegerField("paid, so'm")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.ACTIVE)
    file_id = models.CharField(max_length=200, blank=True, editable=False)
    created_at = models.DateTimeField("bought", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        constraints = [models.UniqueConstraint(fields=["customer", "mod"], condition=Q(status="active"), name="one_active_order_per_mod")]

    def __str__(self):
        return f"Order #{self.pk}"


class Transaction(models.Model):
    class Kind(models.TextChoices):
        TOP_UP = "top_up", "top-up"
        PURCHASE = "purchase", "purchase"
        RETURN = "return", "purchase returned"
        REFUND = "refund", "top-up refunded"
        REFERRAL = "referral", "referral bonus"
        PROMO = "promo", "promo code"
        MANUAL = "manual", "changed by you"

    customer = models.ForeignKey(Customer, models.PROTECT, related_name="transactions")
    amount = models.BigIntegerField("amount, so'm", help_text="Minus takes money away.")
    balance_after = models.BigIntegerField("balance after")
    kind = models.CharField(max_length=10, choices=Kind.choices)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField("time", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "balance change"

    def __str__(self):
        return f"{self.amount:+} so'm"


class DiscountLevel(models.Model):
    name = models.CharField(max_length=40)
    deposited = models.PositiveIntegerField("from total top-ups of, so'm", unique=True)
    percent = models.PositiveSmallIntegerField("discount, %", validators=[MinValueValidator(1), MaxValueValidator(90)])

    class Meta:
        ordering = ["deposited"]

    def __str__(self):
        return f"{self.name}: {self.percent}%"


class PromoCode(models.Model):
    code = models.CharField(max_length=40, unique=True, help_text="Capital and small letters count as the same.")
    bonus = models.PositiveIntegerField("bonus, so'm", validators=[MinValueValidator(1)])
    max_uses = models.PositiveIntegerField("how many people can use it", default=100)
    expires_at = models.DateTimeField("works until", null=True, blank=True)
    is_active = models.BooleanField("switched on", default=True)
    used_by = models.ManyToManyField(Customer, blank=True, editable=False, related_name="promo_codes")

    class Meta:
        ordering = ["-id"]

    def __str__(self):
        return self.code

    def clean(self):
        self.code = self.code.strip().upper()

    def save(self, *args, **kwargs):
        self.code = self.code.strip().upper()
        super().save(*args, **kwargs)


class SupportMessage(models.Model):
    customer = models.ForeignKey(Customer, models.CASCADE, related_name="messages")
    text = models.TextField(blank=True)
    answer = models.TextField(blank=True, max_length=3500, help_text="Saving this sends it to the customer in Telegram.")
    answered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField("received", auto_now_add=True)

    class Meta:
        ordering = ["-id"]
        verbose_name = "customer message"

    def __str__(self):
        return f"Message #{self.pk}"


class SupportLink(models.Model):
    """Which message in an owner's chat belongs to which customer message, so a reply finds its way back."""
    chat = models.BigIntegerField()
    message_id = models.BigIntegerField()
    ticket = models.ForeignKey(SupportMessage, models.CASCADE)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["chat", "message_id"], name="one_link_per_message")]
