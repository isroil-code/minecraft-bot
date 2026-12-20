from datetime import timedelta

from django import template
from django.db.models import Count, Sum
from django.urls import reverse
from django.utils import timezone

from shop.models import Customer, Order, SupportMessage, TopUp
from shop.texts import money

register = template.Library()


@register.simple_tag
def shop_stats():
    day = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    sales = Order.objects.filter(status=Order.Status.ACTIVE)

    def total(since):
        found = sales.filter(created_at__gte=since).aggregate(n=Count("id"), s=Sum("price"))
        return money(found["s"] or 0), f"{found['n']} sold"
    today, week, month = total(day), total(day - timedelta(days=6)), total(day - timedelta(days=29))
    waiting = TopUp.objects.filter(status=TopUp.Status.REVIEW).count()
    unread = SupportMessage.objects.filter(answered_at=None).count()
    page = lambda model, query="": reverse(f"admin:shop_{model}_changelist") + query
    return [
        ("Sales today", *today, page("order"), False),
        ("Last 7 days", *week, page("order"), False),
        ("Last 30 days", *month, page("order"), False),
        ("Customers", Customer.objects.count(), f"{Customer.objects.filter(created_at__gte=day).count()} new today", page("customer"), False),
        ("Receipts to check", waiting, "waiting for you" if waiting else "all done", page("topup", "?status__exact=review"), waiting),
        ("Messages to answer", unread, "waiting for you" if unread else "all done", page("supportmessage", "?answered_at__isempty=1"), unread),
    ]
