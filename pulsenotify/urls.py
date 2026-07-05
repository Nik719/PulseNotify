from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/", include("pulse.urls")),
    # Single-file frontend served at the root — no CORS needed.
    path("", TemplateView.as_view(template_name="index.html"), name="frontend"),
]
