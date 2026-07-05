import logging

from django.shortcuts import get_object_or_404
from django.http import Http404
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import NotificationLog, PriceAlert
from ..serializers import NotificationLogSerializer, PriceAlertSerializer

logger = logging.getLogger("pulse.alerts")


class AlertListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/alerts/ — list the authenticated user's alerts (never others').
    POST /api/alerts/ — create an alert owned by request.user (never from body).
    """

    serializer_class = PriceAlertSerializer

    def get_queryset(self):
        return PriceAlert.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        alert = serializer.save(user=self.request.user)
        logger.info(
            "Alert created: id=%s user=%s route=%s threshold=%s",
            alert.id,
            self.request.user.username,
            alert.route,
            alert.threshold_price,
        )


class AlertDeactivateView(APIView):
    """
    DELETE /api/alerts/<id>/ — soft delete: set status INACTIVE.

    Returns 404 both when the alert doesn't exist and when it belongs to
    another user, so we never leak the existence of other users' alerts.
    """

    def delete(self, request, id):
        alert = get_object_or_404(PriceAlert, id=id)
        if alert.user_id != request.user.id:
            logger.warning(
                "User %s attempted to deactivate alert %s owned by another user",
                request.user.username,
                id,
            )
            raise Http404
        alert.status = PriceAlert.Status.INACTIVE
        alert.save(update_fields=["status"])
        logger.info("Alert deactivated: id=%s user=%s", id, request.user.username)
        return Response({"status": "inactive"}, status=status.HTTP_200_OK)


class MyNotificationsView(generics.ListAPIView):
    """GET /api/notifications/ — notification history for the user's own alerts."""

    serializer_class = NotificationLogSerializer

    def get_queryset(self):
        return NotificationLog.objects.filter(alert__user=self.request.user)
