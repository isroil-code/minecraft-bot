from django.conf import settings
from django.contrib.admin.views.decorators import staff_member_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404
from django.views.static import serve

from .models import TopUp
from .telegram import ApiError, NetworkError, get_api


@staff_member_required
def media(request, path):
    """Pictures and mod files, for signed-in staff only: a paid jar must never have a public link."""
    return serve(request, path, document_root=settings.MEDIA_ROOT)


@staff_member_required
def receipt(request, pk):
    top_up = get_object_or_404(TopUp, pk=pk)
    if not top_up.receipt_id:
        raise Http404
    try:
        data = get_api().download(top_up.receipt_id)
    except (ApiError, NetworkError) as e:
        return HttpResponse(f"Telegram did not give the picture: {e}", status=502, content_type="text/plain")
    kinds = {b"\x89PNG": "image/png", b"%PDF": "application/pdf"}
    kind = "image/jpeg" if data[:3] == b"\xff\xd8\xff" else kinds.get(data[:4], "application/octet-stream")
    return HttpResponse(data, content_type=kind, headers={"X-Content-Type-Options": "nosniff"})
