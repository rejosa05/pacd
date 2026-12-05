from datetime import timedelta

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.http import JsonResponse
from django.shortcuts import render
from django.utils import timezone
from django.views.decorators.http import require_GET

from app.models import ClientDetails, TransactionLog
from ..decorators import role_required


class ProcessOwnerChoiceField(forms.ModelChoiceField):
    def label_from_instance(self, owner):
        full_name = f"{owner.first_name} {owner.last_name}".strip()
        return full_name or owner.username


class PerformanceFilterForm(forms.Form):
    start_date = forms.DateField(
        required=True,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    end_date = forms.DateField(
        required=True,
        widget=forms.DateInput(attrs={"type": "date"}),
    )
    process_owner = ProcessOwnerChoiceField(
        queryset=get_user_model().objects.none(),
        required=False,
        empty_label="All process owners",
    )

    def __init__(self, *args, owner_queryset=None, **kwargs):
        super().__init__(*args, **kwargs)
        input_class = (
            "mt-1 block w-full rounded-lg border border-gray-300 bg-white px-3 py-2 "
            "text-sm text-gray-900 focus:border-blue-500 focus:ring-blue-500 "
            "dark:border-gray-600 dark:bg-gray-700 dark:text-white"
        )
        self.fields["start_date"].widget.attrs["class"] = input_class
        self.fields["end_date"].widget.attrs["class"] = input_class
        self.fields["process_owner"].widget.attrs["class"] = input_class
        if owner_queryset is not None:
            self.fields["process_owner"].queryset = owner_queryset

    def clean(self):
        cleaned_data = super().clean()
        start_date = cleaned_data.get("start_date")
        end_date = cleaned_data.get("end_date")
        if start_date and end_date and end_date < start_date:
            self.add_error("end_date", "End date must be on or after the start date.")
        return cleaned_data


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


@login_required
@role_required("SUPER_ADMIN", "SUB_ADMIN", "STAFF")
def performance_page(request):
    profile = request.user.account_profile
    transactions = TransactionLog.objects.all()
    if profile.role == "STAFF":
        if profile.division_id and profile.unit_id:
            transactions = transactions.filter(
                forwarded_division_id=profile.division_id,
                forwarded_unit_id=profile.unit_id,
            )
        else:
            transactions = transactions.none()

    served_transactions = transactions.filter(transaction_status="Served")
    owner_queryset = get_user_model().objects.filter(
        pk__in=served_transactions.exclude(process_owner_id__isnull=True).values(
            "process_owner_id"
        )
    ).order_by("last_name", "first_name", "username")

    today = timezone.localdate()
    current_week = today - timedelta(days=today.weekday())
    default_start = current_week - timedelta(weeks=7)
    form = PerformanceFilterForm(
        request.GET or None,
        initial={"start_date": default_start, "end_date": today},
        owner_queryset=owner_queryset,
    )

    rows = []
    owner_labels = []
    owner_counts = []
    total_served = 0
    if not form.is_bound or form.is_valid():
        filters = form.cleaned_data if form.is_bound else form.initial
        start_date = filters.get("start_date") or default_start
        end_date = filters.get("end_date") or today
        selected_owner = filters.get("process_owner")
        owner_transactions = served_transactions.filter(
            process_owner__isnull=False,
            created_at__date__gte=start_date,
            created_at__date__lte=end_date,
        )
        if selected_owner:
            owner_transactions = owner_transactions.filter(
                process_owner=selected_owner
            )

        total_served = owner_transactions.count()
        grouped_transactions = owner_transactions.values(
            "process_owner_id",
            "process_owner__first_name",
            "process_owner__last_name",
            "process_owner__username",
        ).annotate(served=Count("id")).order_by(
            "-served",
            "process_owner__last_name",
            "process_owner__first_name",
            "process_owner__username",
        )[:10]

        for rank, item in enumerate(grouped_transactions, start=1):
            owner_name = (
                f'{item["process_owner__first_name"]} '
                f'{item["process_owner__last_name"]}'
            ).strip() or item["process_owner__username"]
            rows.append(
                {
                    "rank": rank,
                    "process_owner": owner_name,
                    "served": item["served"],
                }
            )
            owner_labels.append(owner_name)
            owner_counts.append(item["served"])
    else:
        start_date = default_start
        end_date = today

    return render(
        request,
        "pages/performance.html",
        {
            "filter_form": form,
            "owner_labels": owner_labels,
            "owner_counts": owner_counts,
            "rows": rows,
            "total_served": total_served,
            "owners_ranked": len(rows),
            "start_date": start_date,
            "end_date": end_date,
        },
    )
