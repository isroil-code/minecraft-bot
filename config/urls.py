from django.contrib import admin
from django.urls import path
from django.views.generic import RedirectView

from shop import views

admin.site.site_header = "Meme Mobs shop"
admin.site.site_title = "Meme Mobs shop"
admin.site.index_title = "Shop control"

urlpatterns = [
    path("", RedirectView.as_view(url="/admin/")),
    path("admin/receipt/<int:pk>/", views.receipt, name="receipt"),
    path("admin/", admin.site.urls),
    path("files/<path:path>", views.media),
]
