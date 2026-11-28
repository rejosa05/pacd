from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from app.models import ClientDetails, TransactionLog
from ..decorators import role_required


def get_dashboard_data(profile):
    today = timezone.localdate()
    chart_start = today - timedelta(days=6)
    chart_end = today + timedelta(days=1)
    chart_days = [today - timedelta(days=offset) for offset in range(7)]

    transactions = TransactionLog.objects.all()
    if profile.role == "STAFF":
        transactions = (
            transactions.filter(
                forwarded_division_id=profile.division_id,
                forwarded_unit_id=profile.unit_id,
            )
            if profile.division_id and profile.unit_id
            else transactions.none()
        )

    transaction_totals = transactions.aggregate(
        total=Count("id"),
        completed=Count("id", filter=Q(transaction_status="Served")),
        serving=Count("id", filter=Q(transaction_status="Serving")),
    )

    daily_totals = {
        row["day"]: row["total"]
        for row in transactions.filter(
            created_at__date__gte=chart_start,
            created_at__date__lt=chart_end,
        )
        .annotate(day=TruncDate("created_at"))
        .values("day")
        .annotate(total=Count("id"))
    }

    status_totals = {
        row["transaction_status"]: row["total"]
        for row in transactions.values("transaction_status").annotate(
            total=Count("id")
        )
    }

    recent_transactions = []
    for log in (
        transactions.select_related("client", "forwarded_division", "forwarded_unit")
        .order_by("-created_at")[:8]
    ):
        client = log.client
        queue_prefix = "P" if client.client_lane_type == "Priority" else "R"
        window_parts = [
            part
            for part in (
                log.forwarded_division.name if log.forwarded_division else "",
                log.forwarded_unit.name if log.forwarded_unit else "",
            )
            if part
        ]

        recent_transactions.append(
            {
                "queue_no": f"{queue_prefix}-{client.client_queue_no:03d}",
                "window": " / ".join(window_parts) or "—",
                "client": (
                    f"{client.client_firstname} {client.client_lastname}"
                ).strip(),
                "status": log.transaction_status,
                "created_at": timezone.localtime(log.created_at).strftime(
                    "%b %d, %I:%M %p"
                ),
            }
        )

    status_labels = [value for value, _ in TransactionLog.STATUS_CHOICES]
    client_total = (
        transactions.order_by()
        .values("client_id")
        .distinct()
        .count()
        if profile.role == "STAFF"
        else ClientDetails.objects.count()
    )

    return {
        "totals": {
            "transactions": transaction_totals["total"],
            "clients": client_total,
            "completed": transaction_totals["completed"],
            "serving": transaction_totals["serving"],
        },
        "weekly": {
            "labels": [day.strftime("%b %d") for day in chart_days],
            "counts": [daily_totals.get(day, 0) for day in chart_days],
        },
        "statuses": {
            "labels": status_labels,
            "counts": [status_totals.get(status, 0) for status in status_labels],
        },
        "recent": recent_transactions,
    }


@login_required
@role_required("SUPER_ADMIN", "SUB_ADMIN", "STAFF")
def dashboard_page(request):
    return render(
        request,
        "pages/dashboard.html",
        {
            "dashboard_data": get_dashboard_data(request.user.account_profile),
        },
    )


@login_required
@require_GET
@role_required("SUPER_ADMIN", "SUB_ADMIN", "STAFF")
def dashboard_data_api(request):
    return JsonResponse(get_dashboard_data(request.user.account_profile))