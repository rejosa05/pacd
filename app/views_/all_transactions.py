import json
from datetime import datetime

from django.contrib.auth.decorators import login_required
from django.db.models import OuterRef, Q, Subquery
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from app.utilities._activity_log import log_activity
from django.views.decorators.http import require_GET, require_POST
from ..decorators import role_required
from django.utils import timezone

from app.models import (
    ActivityLog,
    TransactionLog,
    Division,
    Unit,
)


@login_required
@role_required("SUPER_ADMIN", "SUB_ADMIN", "STAFF")
def transaction_logs_page(request):
    """
    Main Transaction Logs page.
    """

    return render(request, "pages/all_transactions.html")


@login_required
@require_GET
def transaction_logs_api(request):
    """
    Returns paginated transaction logs + dashboard statistics.
    """

    page = int(request.GET.get("page", 1))
    page_size = 10

    search = request.GET.get("search", "").strip()
    status = request.GET.get("status", "").strip()
    date_from = request.GET.get("date_from", "").strip()
    date_to = request.GET.get("date_to", "").strip()

    queryset = TransactionLog.objects.select_related(
        "client",
        "forwarded_division",
        "forwarded_unit",
        "pacd_officer",
        "process_owner",
        "service",
    ).annotate(
        date_resolved=Subquery(
            ActivityLog.objects.filter(
                transaction_id=OuterRef("pk"),
                action__in=("SERVE", "CATERED"),
            )
            .order_by("-created_at")
            .values("created_at")[:1]
        )
    ).order_by("-created_at")

    profile = request.user.account_profile
    role = profile.role.upper()

    if role == "STAFF":
        if not profile.division_id or not profile.unit_id:
            queryset = queryset.none()

        else:
            queryset = (
                queryset.filter(
                    forwarded_division_id=profile.division_id,
                    forwarded_unit_id=profile.unit_id,
                )
                .exclude(
                    forwarded_division__isnull=True,
                )
                .exclude(
                    forwarded_unit__isnull=True,
                )
            )

    elif role in ["SUPER_ADMIN", "SUB_ADMIN"]:
        pass
    else:
        queryset = queryset.none()

    if search:
        queryset = queryset.filter(
            Q(client__client_firstname__icontains=search)
            | Q(client__client_lastname__icontains=search)
            | Q(transaction_type__icontains=search)
            | Q(details__icontains=search)
            | Q(remarks__icontains=search)
            | Q(forwarded_division__name__icontains=search)
            | Q(forwarded_unit__name__icontains=search)
            | Q(action__icontains=search)
            | Q(transaction_status__icontains=search)
        )

    # -------------------------------------------------
    # STATUS
    # -------------------------------------------------

    if status:
        queryset = queryset.filter(transaction_status=status)

    # -------------------------------------------------
    # DATE FROM
    # -------------------------------------------------

    if date_from:
        try:
            date_from_obj = datetime.strptime(date_from, "%Y-%m-%d").date()

            queryset = queryset.filter(created_at__date__gte=date_from_obj)

        except ValueError:
            pass

    # -------------------------------------------------
    # DATE TO
    # -------------------------------------------------

    if date_to:
        try:
            date_to_obj = datetime.strptime(date_to, "%Y-%m-%d").date()

            queryset = queryset.filter(created_at__date__lte=date_to_obj)

        except ValueError:
            pass

    # -------------------------------------------------
    # PAGINATION
    # -------------------------------------------------

    total_filtered = queryset.count()

    total_pages = max(1, (total_filtered + page_size - 1) // page_size)

    if page < 1:
        page = 1

    if page > total_pages:
        page = total_pages

    start = (page - 1) * page_size
    end = start + page_size

    logs = queryset[start:end]

    # -------------------------------------------------
    # SERIALIZE LOGS
    # -------------------------------------------------

    data = []

    for log in logs:
        process_owner = ""

        client_name = ""
        process_owner = ""
        if log.process_owner:
            first_name = log.process_owner.first_name or ""
            last_name = log.process_owner.last_name or ""

            if first_name and last_name:
                process_owner = f"{first_name[0].upper()}. {last_name}"
            else:
                process_owner = first_name or last_name or log.process_owner.username

        if log.client:
            first_name = getattr(log.client, "client_firstname", "") or ""

            last_name = getattr(log.client, "client_lastname", "") or ""

            client_name = f"{first_name} {last_name}".strip()

            # fallback if using client_fullname
            if not client_name:
                client_name = getattr(log.client, "client_fullname", "") or ""

        forwarded_to = ""

        if log.forwarded_division:
            forwarded_to = log.forwarded_division.name

        if log.forwarded_unit:
            if forwarded_to:
                forwarded_to += " / "

            forwarded_to += log.forwarded_unit.name

        data.append(
            {
                "uid": str(log.uid),
                "transaction_no": f"TRX-{log.created_at:%Y}-{log.id}",
                "client_id": log.client_id,
                "client": client_name,
                "queue_no": getattr(log.client, "client_queue_no", ""),
                "action": log.action,
                "details": log.details or "",
                "transaction_type": log.transaction_type or "",
                "transaction_type": (log.transaction_type or ""),
                "transaction_status": (log.transaction_status or ""),
                "forwarded_division": (
                    log.forwarded_division.name if log.forwarded_division else ""
                ),
                "forwarded_unit": (
                    log.forwarded_unit.name if log.forwarded_unit else ""
                ),
                "forwarded_to": forwarded_to,
                "division_unit": " / ".join(
                    item
                    for item in (
                        log.forwarded_division.name if log.forwarded_division else "",
                        log.forwarded_unit.name if log.forwarded_unit else "",
                    )
                    if item
                ),
                "citizen_charter": (log.citizen_charter or ""),
                "service": (str(log.service) if log.service else ""),
                "has_deficiency": (log.has_deficiency or ""),
                "deficiency_details": (log.deficiency_details or ""),
                "resolved": (log.resolved or ""),
                "deficiency_status": (log.deficiency_status or ""),
                "remarks": (log.remarks or ""),
                "survey_form": (log.survey_form or ""),
                "pacd_officer": (log.pacd_officer.username if log.pacd_officer else ""),
                "process_owner": (process_owner if log.process_owner else ""),
                "created_at": timezone.localtime(log.created_at).strftime(
                    "%b %d, %Y %I:%M %p"
                ),
                "date_resolved": (
                    timezone.localtime(log.date_resolved).strftime("%Y-%m-%d %H:%M:%S")
                    if log.date_resolved
                    else ""
                ),
            }
        )

    # -------------------------------------------------
    # GLOBAL STATISTICS
    # -------------------------------------------------
    stats = {
        "total": queryset.count(),
        "waiting": queryset.filter(transaction_status="Waiting").count(),
        "forwarded": queryset.filter(transaction_status="Forwarded").count(),
        "serving": queryset.filter(transaction_status="Serving").count(),
        "served": queryset.filter(transaction_status="Served").count(),
        "skipped": queryset.filter(transaction_status="Skipped").count(),
        "catered": queryset.filter(transaction_status="Catered").count(),
    }
    return JsonResponse(
        {
            "success": True,
            "logs": data,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total_filtered,
                "total_pages": total_pages,
            },
            "stats": stats,
        }
    )


@login_required
@require_GET
def transaction_log_detail(request, uid):

    log = get_object_or_404(
        TransactionLog.objects.select_related(
            "client",
            "forwarded_division",
            "forwarded_unit",
            "pacd_officer",
            "process_owner",
            "service",
        ),
        uid=uid,
    )

    client_name = ""

    if log.client:

        first_name = getattr(log.client, "client_firstname", "") or ""

        last_name = getattr(log.client, "client_lastname", "") or ""

        client_name = f"{first_name} {last_name}".strip()

        if not client_name:
            client_name = getattr(log.client, "client_fullname", "") or ""

    next_transaction = (
        TransactionLog.objects.filter(
            client_id=log.client_id, created_at__gt=log.created_at
        )
        .order_by("created_at", "pk")
        .first()
    )
    legacy_activity_filter = Q(
        client_id=log.client_id,
        transaction__isnull=True,
        created_at__gte=log.created_at,
    )
    if next_transaction:
        legacy_activity_filter &= Q(
            created_at__lt=next_transaction.created_at
        )

    activity_filter = (
        Q(transaction_id=log.pk)
        | legacy_activity_filter
        | Q(
            client_id=log.client_id,
            transaction__isnull=True,
            action="CREATE",
            module="Kiosk",
        )
    )
    activity_logs = list(
        ActivityLog.objects.filter(activity_filter)
        .select_related(
            "user",
            "transaction__forwarded_division",
            "transaction__forwarded_unit",
        )
        .order_by("created_at", "pk")
    )
    history = []
    has_kiosk_registration = False

    activity_titles = {
        "CREATE": ("Activity recorded", "activity", ""),
        "UPDATE": ("Transaction updated", "update", ""),
        "UPDATED": ("Transaction updated", "update", ""),
        "DELETED": ("Transaction deleted", "update", ""),
        "FORWARDED": ("Forwarded to processor", "forward", "Forwarded"),
        "SERVING": ("Processing started", "serving", "Serving"),
        "SERVE": ("Transaction completed", "completed", "Served"),
        "SKIP": ("Transaction skipped", "skipped", "Skipped"),
        "CATERED": ("Transaction catered", "completed", "Catered"),
        "STATUS_CHANGE": ("Status changed", "update", ""),
    }

    for activity in activity_logs:
        if activity.action == "CREATE" and activity.module == "Kiosk":
            has_kiosk_registration = True

        title, icon, status = activity_titles.get(
            activity.action, (activity.get_action_display(), "activity", "")
        )
        if activity.action == "CREATE" and activity.module == "Kiosk":
            title, icon, status = "Registered at kiosk", "kiosk", "Waiting"

        actor = ""
        if activity.user:
            actor = activity.user.get_full_name().strip() or activity.user.username
        elif activity.module == "Kiosk":
            actor = "Kiosk"

        forwarded_to = ""
        if activity.transaction:
            division = activity.transaction.forwarded_division
            unit = activity.transaction.forwarded_unit
            forwarded_to = " / ".join(
                item for item in (
                    division.name if division else "",
                    unit.name if unit else "",
                ) if item
            )

        history.append(
            {
                "title": title,
                "icon": icon,
                "actor": actor,
                "status": status,
                "forwarded_to": forwarded_to,
                "remarks": activity.description or "",
                "created_at": timezone.localtime(activity.created_at).strftime(
                    "%b %d, %Y %I:%M %p"
                ),
                "_sort_at": activity.created_at,
                "_sort_pk": activity.pk,
            }
        )

    if not has_kiosk_registration:
        history.append(
            {
                "title": "Registered at kiosk",
                "icon": "kiosk",
                "actor": "Kiosk",
                "status": "Waiting",
                "forwarded_to": "",
                "remarks": "Client registered and received a queue number.",
                "created_at": timezone.localtime(log.client.date_created).strftime(
                    "%b %d, %Y %I:%M %p"
                ),
                "_sort_at": log.client.date_created,
                "_sort_pk": 0,
            }
        )

    if not history or not any(
        entry["_sort_at"] >= log.created_at for entry in history
    ):
        history.append(
            {
                "title": "Transaction recorded",
                "icon": "transaction",
                "actor": "",
                "status": log.transaction_status,
                "forwarded_to": "",
                "remarks": log.details or "",
                "created_at": timezone.localtime(log.created_at).strftime(
                    "%b %d, %Y %I:%M %p"
                ),
                "_sort_at": log.created_at,
                "_sort_pk": log.pk,
            }
        )

    history.sort(key=lambda entry: (entry["_sort_at"], entry["_sort_pk"]))
    for entry in history:
        del entry["_sort_at"]
        del entry["_sort_pk"]

    return JsonResponse(
        {
            "success": True,
            "log": {
                "uid": str(log.uid),
                "address": log.client.client_address,
                "contact": log.client.client_contact,
                "gender": log.client.client_gender,
                "lane": log.client.client_lane_type,
                "client": client_name,
                "queue_no": getattr(log.client, "client_queue_no", ""),
                "action": log.action,
                "details": log.details or "",
                "transaction_type": (log.transaction_type or ""),
                "transaction_status": (log.transaction_status or ""),
                "citizen_charter": (log.citizen_charter or ""),
                "service": (str(log.service) if log.service else ""),
                "has_deficiency": (log.has_deficiency or ""),
                "deficiency_details": (log.deficiency_details or ""),
                "resolved": (log.resolved or ""),
                "deficiency_status": (log.deficiency_status or ""),
                "forwarded_division": (
                    log.forwarded_division.name if log.forwarded_division else ""
                ),
                "forwarded_unit": (
                    log.forwarded_unit.name if log.forwarded_unit else ""
                ),
                "remarks": log.remarks or "",
                "survey_form": (log.survey_form or ""),
                "pacd_officer": (log.pacd_officer.username if log.pacd_officer else ""),
                "process_owner": (
                    log.process_owner.username if log.process_owner else ""
                ),
                "created_at": log.created_at.strftime("%b %d, %Y %I:%M %p"),
                "history": history,
            },
        }
    )


@login_required
@role_required("SUPER_ADMIN", "SUB_ADMIN", "STAFF")
def acknowledgement_receipt(request, uid):
    log = get_object_or_404(
        TransactionLog.objects.select_related(
            "client__client_org",
            "service",
            "process_owner",
        ),
        uid=uid,
    )

    if (
        request.user.account_profile.role.upper() == "STAFF"
        and log.process_owner_id != request.user.id
    ):
        return JsonResponse({"success": False}, status=404)

    completion_activity = (
        ActivityLog.objects.filter(transaction=log, action="SERVE")
        .select_related("user")
        .order_by("-created_at")
        .first()
    )
    completed_by_name = ""
    if completion_activity and completion_activity.user:
        completed_by_name = (
            completion_activity.user.get_full_name().strip()
            or completion_activity.user.username
        )
    elif log.process_owner:
        completed_by_name = (
            log.process_owner.get_full_name().strip() or log.process_owner.username
        )

    return render(
        request,
        "pages/acknowledgement.html",
        {
            "transaction": log,
            "client": log.client,
            "services": log.service,
            "transaction_no": f"TRX-{log.created_at:%Y}-{log.id}",
            "date_issued": (
                completion_activity.created_at if completion_activity else log.created_at
            ),
            "completed_by_name": completed_by_name,
        },
    )


@login_required
@require_POST
def transaction_log_update(request, uid):

    log = get_object_or_404(
        TransactionLog,
        uid=uid,
    )

    try:
        body = json.loads(request.body.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"success": False, "message": "Invalid request."},
            status=400,
        )

    old_values = {
        "action": log.action,
        "transaction_status": log.transaction_status,
        "transaction_type": log.transaction_type,
        "details": log.details,
        "remarks": log.remarks,
        "citizen_charter": log.citizen_charter,
        "has_deficiency": log.has_deficiency,
        "deficiency_details": log.deficiency_details,
        "resolved": log.resolved,
        "deficiency_status": log.deficiency_status,
        "survey_form": log.survey_form,
    }

    action = body.get("action")

    if action in dict(TransactionLog.ACTION_CHOICES):
        log.action = action

    status = body.get("transaction_status")

    valid_statuses = dict(TransactionLog.STATUS_CHOICES)

    if status in valid_statuses:
        log.transaction_status = status

    transaction_type = body.get("transaction_type")

    if transaction_type is not None:
        log.transaction_type = transaction_type

    details = body.get("details")

    if details is not None:
        log.details = details

    remarks = body.get("remarks")

    if remarks is not None:
        log.remarks = remarks

    citizen_charter = body.get("citizen_charter")

    if citizen_charter in ["Yes", "No", ""]:
        log.citizen_charter = citizen_charter or None

    has_deficiency = body.get("has_deficiency")

    if has_deficiency in ["Yes", "No", ""]:
        log.has_deficiency = has_deficiency or None

    deficiency_details = body.get("deficiency_details")

    if deficiency_details is not None:
        log.deficiency_details = deficiency_details

    resolved = body.get("resolved")

    if resolved in ["Yes", "No", ""]:
        log.resolved = resolved or None

    deficiency_status = body.get("deficiency_status")

    if deficiency_status is not None:
        log.deficiency_status = deficiency_status

    survey_form = body.get("survey_form")

    if survey_form in ["CSM", "CSS", ""]:
        log.survey_form = survey_form or None

    field_labels = {
        "action": "Action",
        "transaction_status": "Status",
        "transaction_type": "Transaction Type",
        "details": "Details",
        "remarks": "Remarks",
        "citizen_charter": "Citizen Charter",
        "has_deficiency": "Has Deficiency",
        "deficiency_details": "Deficiency Details",
        "resolved": "Resolved",
        "deficiency_status": "Deficiency Status",
        "survey_form": "Survey Form",
    }

    changes = []

    for field, old_value in old_values.items():
        new_value = getattr(log, field)

        if old_value != new_value:
            old_display = old_value or "None"
            new_display = new_value or "None"

            changes.append(f"{field_labels[field]}: {old_display} → {new_display}")

    status_changed = old_values["transaction_status"] != log.transaction_status
    completed_now = status_changed and log.transaction_status in ("Served", "Catered")
    if completed_now:
        if request.user.account_profile.role.upper() == "STAFF":
            log.process_owner = request.user
        else:
            log.pacd_officer = request.user

    log.save()

    client_name = (
        f"{(log.client.client_firstname or '')[:1].upper()}. "
        f"{log.client.client_lastname}"
    )

    if changes:
        description = f"Updated transaction: {client_name} — " + "; ".join(changes)
    else:
        description = f"Updated transaction: {client_name}"

    log_activity(
        user=request.user,
        action=(
            "SERVE" if completed_now else "STATUS_CHANGE" if status_changed else "UPDATE"
        ),
        module="AllTransactions",
        description=description,
        client=log.client,
        transaction=log,
        ip_address=request.META.get("REMOTE_ADDR"),
    )

    response_data = {
        "success": True,
        "message": "Transaction log updated successfully.",
    }
    if completed_now:
        response_data["receipt_url"] = reverse(
            "acknowledgement_receipt", args=[log.uid]
        )

    return JsonResponse(response_data)


@login_required
@require_POST
def transaction_log_delete(request, uid):
    log = get_object_or_404(
        TransactionLog,
        uid=uid,
    )
    transaction_no = f"TXN{datetime.now():%Y}{log.id:04d}"
    log.delete()

    log_activity(
        user=request.user,
        action="DELETED",
        module="AllTransactions",
        description=f"Deleted transaction No. {transaction_no} for client: {log.client.client_firstname[:1].upper()}. {log.client.client_lastname}",
        client=log.client,
        transaction=log.id,
        ip_address=request.META.get("REMOTE_ADDR"),
    )

    return JsonResponse(
        {
            "success": True,
            "message": "Transaction log deleted successfully.",
        }
    )
