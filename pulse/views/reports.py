import logging

from django.db.models import Count, Q
from rest_framework.response import Response
from rest_framework.views import APIView

from ..models import NotificationLog, PriceAlert
from ..permissions import IsAdminUser

logger = logging.getLogger("pulse.reports")


class AdminSummaryView(APIView):
    """
    GET /api/admin/summary/ — platform-wide stats. Admin role only (403 otherwise).

    All counting is done in the database (aggregate/annotate) — no Python loops.
    """

    permission_classes = [IsAdminUser]

    def get(self, request):
        alert_stats = PriceAlert.objects.aggregate(
            total_alerts=Count("id"),
            active_alerts=Count("id", filter=Q(status=PriceAlert.Status.ACTIVE)),
            triggered_alerts=Count("id", filter=Q(status=PriceAlert.Status.TRIGGERED)),
        )
        notification_stats = NotificationLog.objects.aggregate(total=Count("id"))
        top_routes = [
            {"route": f"{row['origin']}-{row['destination']}", "alert_count": row["alert_count"]}
            for row in (
                PriceAlert.objects.values("origin", "destination")
                .annotate(alert_count=Count("id"))
                .order_by("-alert_count")[:5]
            )
        ]
        logger.info("Admin summary viewed by %s", request.user.username)
        return Response(
            {
                **alert_stats,
                "total_notifications": notification_stats["total"],
                "top_routes": top_routes,
            }
        )
