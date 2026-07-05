from django.urls import path

from .views import (
    AdminSummaryView,
    AlertDeactivateView,
    AlertListCreateView,
    FlightPriceCalendarView,
    FlightPriceView,
    LoginView,
    MyNotificationsView,
    RegisterView,
)

urlpatterns = [
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/login/", LoginView.as_view(), name="login"),
    path("alerts/", AlertListCreateView.as_view(), name="alerts"),
    path("alerts/<int:id>/", AlertDeactivateView.as_view(), name="alert-deactivate"),
    path("notifications/", MyNotificationsView.as_view(), name="my-notifications"),
    path("flights/price/", FlightPriceView.as_view(), name="flight-price"),
    path("flights/price/calendar/", FlightPriceCalendarView.as_view(), name="flight-price-calendar"),
    path("admin/summary/", AdminSummaryView.as_view(), name="admin-summary"),
]
