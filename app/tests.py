import json
from datetime import timedelta

from django.contrib.auth.models import User
from django.test import TestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from .models import (
    AccountDetails,
    ActivityLog,
    ClientDetails,
    Division,
    ServicesDetails,
    TransactionLog,
    Unit,
)


class DashboardDataTests(TestCase):
    def setUp(self):
        self.division = Division.objects.create(name="Division A")
        self.other_division = Division.objects.create(name="Division B")
        self.unit = Unit.objects.create(name="Unit A")
        self.other_unit = Unit.objects.create(name="Unit B")
        staff_user = User.objects.create_user(username="staff")
        AccountDetails.objects.create(
            user=staff_user,
            role="STAFF",
            division=self.division,
            unit=self.unit,
        )
        self.staff_user = staff_user

        pacd_user = User.objects.create_user(username="pacd")
        AccountDetails.objects.create(user=pacd_user, role="SUPER_ADMIN")
        self.pacd_user = pacd_user

        self.division_client = ClientDetails.objects.create(
            client_firstname="Division", client_lastname="Client"
        )
        self.other_client = ClientDetails.objects.create(
            client_firstname="Other", client_lastname="Client"
        )
        ClientDetails.objects.create(
            client_firstname="Unassigned", client_lastname="Client"
        )

        TransactionLog.objects.create(
            client=self.division_client,
            action="Served",
            transaction_status="Served",
            forwarded_division=self.division,
            forwarded_unit=self.unit,
        )
        TransactionLog.objects.create(
            client=self.division_client,
            action="Serving",
            transaction_status="Serving",
            forwarded_division=self.division,
            forwarded_unit=self.unit,
        )
        TransactionLog.objects.create(
            client=self.other_client,
            action="Served",
            transaction_status="Served",
            forwarded_division=self.other_division,
            forwarded_unit=self.other_unit,
        )
        TransactionLog.objects.create(
            client=self.other_client,
            action="Served",
            transaction_status="Served",
            forwarded_division=self.division,
            forwarded_unit=self.other_unit,
        )

    def get_dashboard_data(self, user):
        self.client.force_login(user)
        response = self.client.get(reverse("dashboard_data_api"))
        self.assertEqual(response.status_code, 200)
        return response.json()

    def test_staff_dashboard_is_limited_to_their_unit(self):
        data = self.get_dashboard_data(self.staff_user)

        self.assertEqual(
            data["totals"],
            {"transactions": 2, "clients": 1, "completed": 1, "serving": 1},
        )
        self.assertEqual({item["client"] for item in data["recent"]}, {"Division Client"})
        self.assertEqual(sum(data["statuses"]["counts"]), 2)
        self.assertEqual(sum(data["weekly"]["counts"]), 2)
        today = timezone.localdate()
        self.assertEqual(
            data["weekly"]["labels"],
            [
                (today - timedelta(days=offset)).strftime("%b %d")
                for offset in range(7)
            ],
        )

    def test_staff_chart_covers_today_and_previous_six_dates(self):
        old_transaction = TransactionLog.objects.create(
            client=self.division_client,
            action="Served",
            transaction_status="Served",
            forwarded_division=self.division,
            forwarded_unit=self.unit,
        )
        TransactionLog.objects.filter(pk=old_transaction.pk).update(
            created_at=timezone.now() - timedelta(days=7)
        )

        data = self.get_dashboard_data(self.staff_user)

        self.assertEqual(data["totals"]["transactions"], 3)
        self.assertEqual(sum(data["weekly"]["counts"]), 2)

    def test_pacd_dashboard_includes_all_transactions_and_clients(self):
        data = self.get_dashboard_data(self.pacd_user)

        self.assertEqual(
            data["totals"],
            {"transactions": 4, "clients": 3, "completed": 3, "serving": 1},
        )
        self.assertEqual(
            {item["client"] for item in data["recent"]},
            {"Division Client", "Other Client"},
        )

class QueueDisplayApiTests(TestCase):
    def test_forwarded_waiting_clients_are_exposed_by_unit(self):
        division = Division.objects.create(name="RLED")
        unit = Unit.objects.create(name="Licensing")
        client = ClientDetails.objects.create(
            client_firstname="Waiting",
            client_lastname="Client",
            client_lane_type="Regular",
            client_status="Forwarded",
        )

        TransactionLog.objects.create(
            client=client,
            action="Forwarded",
            transaction_status="Forwarded",
            forwarded_division=division,
            forwarded_unit=unit,
        )

        response = self.client.get(reverse("display_queue_api"))

        self.assertEqual(response.status_code, 200)
        forwarded = response.json()["forwarded"]["RLED"]
        self.assertEqual(len(forwarded), 1)
        self.assertEqual(forwarded[0]["queue_no"], f"R-{client.client_queue_no:03d}")
        self.assertEqual(forwarded[0]["unit"], "Licensing")

    def test_serving_client_is_not_in_forwarded_waiting_list(self):
        division = Division.objects.create(name="MSD")
        unit = Unit.objects.create(name="Records")
        client = ClientDetails.objects.create(
            client_firstname="Serving",
            client_lastname="Client",
            client_lane_type="Priority",
            client_status="Serving",
        )

        TransactionLog.objects.create(
            client=client,
            action="Serving",
            transaction_status="Serving",
            forwarded_division=division,
            forwarded_unit=unit,
        )

        response = self.client.get(reverse("display_queue_api"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["forwarded"]["MSD"], [])

    def test_forwarded_waiting_list_is_limited_to_ten_clients(self):
        division = Division.objects.create(name="LHSD")
        unit = Unit.objects.create(name="Health")

        for number in range(11):
            client = ClientDetails.objects.create(
                client_firstname=f"Waiting{number}",
                client_lastname="Client",
                client_lane_type="Regular",
                client_status="Forwarded",
            )
            TransactionLog.objects.create(
                client=client,
                action="Forwarded",
                transaction_status="Forwarded",
                forwarded_division=division,
                forwarded_unit=unit,
            )

        response = self.client.get(reverse("display_queue_api"))

        self.assertEqual(response.status_code, 200)
        total_forwarded = sum(
            len(transactions) for transactions in response.json()["forwarded"].values()
        )
        self.assertEqual(total_forwarded, 10)


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    }
)
class PerformancePageTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username="performance-admin")
        AccountDetails.objects.create(user=user, role="SUPER_ADMIN")
        self.user = user
        self.owner_one = User.objects.create_user(
            username="process-owner-one", first_name="Owner", last_name="One"
        )
        self.owner_two = User.objects.create_user(
            username="process-owner-two", first_name="Owner", last_name="Two"
        )
        self.client_one = ClientDetails.objects.create(
            client_firstname="Client", client_lastname="One"
        )
        self.client_two = ClientDetails.objects.create(
            client_firstname="Client", client_lastname="Two"
        )

    def create_transaction(self, client, status, created_at, process_owner=None):
        transaction = TransactionLog.objects.create(
            client=client,
            action="Served" if status == "Served" else "Serving",
            transaction_status=status,
            process_owner=process_owner,
        )
        TransactionLog.objects.filter(pk=transaction.pk).update(created_at=created_at)
        return transaction

    def test_filters_served_transactions_by_date_and_process_owner(self):
        today = timezone.localdate()
        self.create_transaction(
            self.client_one,
            "Served",
            timezone.now() - timedelta(days=2),
            self.owner_one,
        )
        self.create_transaction(
            self.client_one,
            "Served",
            timezone.now() - timedelta(days=8),
            self.owner_one,
        )
        self.create_transaction(
            self.client_two,
            "Served",
            timezone.now() - timedelta(days=2),
            self.owner_two,
        )
        self.create_transaction(
            self.client_one,
            "Serving",
            timezone.now() - timedelta(days=1),
            self.owner_one,
        )
        self.create_transaction(
            self.client_one,
            "Served",
            timezone.now() - timedelta(days=30),
            self.owner_one,
        )
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("performance"),
            {
                "start_date": (today - timedelta(days=14)).isoformat(),
                "end_date": today.isoformat(),
                "process_owner": self.owner_one.pk,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_served"], 2)
        self.assertEqual(response.context["owners_ranked"], 1)
        self.assertEqual(response.context["rows"][0]["process_owner"], "Owner One")
        self.assertEqual(response.context["rows"][0]["served"], 2)

    def test_shows_only_top_ten_owners_ordered_by_served_count(self):
        now = timezone.now()
        for owner_number in range(1, 13):
            owner = User.objects.create_user(
                username=f"owner-{owner_number:02d}",
                first_name="Owner",
                last_name=f"{owner_number:02d}",
            )
            for _ in range(owner_number):
                self.create_transaction(
                    self.client_one, "Served", now, process_owner=owner
                )
        self.client.force_login(self.user)

        response = self.client.get(reverse("performance"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_served"], 78)
        self.assertEqual(response.context["owners_ranked"], 10)
        self.assertEqual(
            [row["served"] for row in response.context["rows"]],
            list(range(12, 2, -1)),
        )

    def test_staff_only_sees_transactions_in_their_unit(self):
        division = Division.objects.create(name="Performance Division")
        other_division = Division.objects.create(name="Other Performance Division")
        unit = Unit.objects.create(name="Performance Unit")
        other_unit = Unit.objects.create(name="Other Performance Unit")
        staff_user = User.objects.create_user(username="performance-staff")
        AccountDetails.objects.create(
            user=staff_user, role="STAFF", division=division, unit=unit
        )
        TransactionLog.objects.create(
            client=self.client_one,
            action="Served",
            transaction_status="Served",
            forwarded_division=division,
            forwarded_unit=unit,
            process_owner=self.owner_one,
        )
        TransactionLog.objects.create(
            client=self.client_two,
            action="Served",
            transaction_status="Served",
            forwarded_division=other_division,
            forwarded_unit=other_unit,
            process_owner=self.owner_two,
        )
        self.client.force_login(staff_user)

        response = self.client.get(reverse("performance"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_served"], 1)
        self.assertEqual(response.context["owners_ranked"], 1)

    def test_reversed_date_range_shows_validation_error(self):
        today = timezone.localdate()
        self.client.force_login(self.user)

        response = self.client.get(
            reverse("performance"),
            {
                "start_date": today.isoformat(),
                "end_date": (today - timedelta(days=1)).isoformat(),
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["total_served"], 0)
        self.assertIn("end_date", response.context["filter_form"].errors)


class ActivityLogsPageTests(TestCase):
    @override_settings(
        STORAGES={
            "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
            "staticfiles": {
                "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
            },
        }
    )
    def test_activity_logs_page_shows_ten_database_records_per_page(self):
        user = User.objects.create_user(username="activity-user")
        AccountDetails.objects.create(user=user, role="SUPER_ADMIN")
        self.client.force_login(user)
        base_time = timezone.now()
        for index in range(12):
            activity = ActivityLog.objects.create(
                user=user,
                action="CREATE",
                module="Transactions",
                description=f"Activity {index}",
                ip_address="192.0.2.1",
            )
            ActivityLog.objects.filter(pk=activity.pk).update(
                created_at=base_time + timedelta(seconds=index)
            )

        first_page = self.client.get(reverse("logs_"))
        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(len(first_page.context["page_obj"].object_list), 10)
        self.assertContains(first_page, "Activity 11")
        self.assertContains(first_page, "activity-user")
        self.assertNotContains(first_page, "Activity 1</td>")

        second_page = self.client.get(reverse("logs_"), {"page": 2})
        self.assertEqual(second_page.status_code, 200)
        self.assertEqual(len(second_page.context["page_obj"].object_list), 2)
        self.assertContains(second_page, "Activity 1")
        self.assertContains(second_page, "Activity 0")


class TransactionLogsApiTests(TestCase):
    def test_api_exposes_csv_fields_and_completion_date(self):
        user = User.objects.create_user(username="pacd-officer")
        AccountDetails.objects.create(user=user, role="SUPER_ADMIN")
        self.client.force_login(user)

        division = Division.objects.create(name="Records Division")
        unit = Unit.objects.create(name="Archive Unit")
        client = ClientDetails.objects.create(
            client_firstname="CSV",
            client_lastname="Client",
        )
        resolved_at = timezone.now() - timedelta(minutes=5)
        transaction = TransactionLog.objects.create(
            client=client,
            action="Served",
            transaction_type="Document request",
            details="Requested a certified copy",
            citizen_charter="Yes",
            forwarded_division=division,
            forwarded_unit=unit,
            process_owner=user,
            pacd_officer=user,
            transaction_status="Served",
            survey_form="CSM",
        )
        ActivityLog.objects.create(
            user=user,
            action="SERVE",
            module="TransactionLog",
            transaction=transaction,
            client=client,
        )
        ActivityLog.objects.filter(transaction=transaction).update(
            created_at=resolved_at
        )
        unresolved_transaction = TransactionLog.objects.create(
            client=client,
            action="Serving",
            transaction_status="Serving",
        )

        response = self.client.get(reverse("transaction_logs_api"))

        self.assertEqual(response.status_code, 200)
        logs = {item["uid"]: item for item in response.json()["logs"]}
        resolved_log = logs[str(transaction.uid)]
        self.assertEqual(
            resolved_log["transaction_no"],
            f"TRX-{transaction.created_at:%Y}-{transaction.pk}",
        )
        self.assertEqual(resolved_log["client_id"], client.pk)
        self.assertEqual(resolved_log["transaction_type"], "Document request")
        self.assertEqual(resolved_log["details"], "Requested a certified copy")
        self.assertEqual(resolved_log["citizen_charter"], "Yes")
        self.assertEqual(resolved_log["pacd_officer"], user.username)
        self.assertEqual(resolved_log["division_unit"], "Records Division / Archive Unit")
        self.assertEqual(resolved_log["process_owner"], user.username)
        self.assertEqual(resolved_log["transaction_status"], "Served")
        self.assertEqual(resolved_log["survey_form"], "CSM")
        self.assertEqual(
            resolved_log["date_resolved"],
            timezone.localtime(resolved_at).strftime("%Y-%m-%d %H:%M:%S"),
        )
        self.assertEqual(logs[str(unresolved_transaction.uid)]["date_resolved"], "")


class TransactionLogDetailTests(TestCase):
    def test_detail_includes_chronological_transaction_history(self):
        user = User.objects.create_user(username="processor")
        self.client.force_login(user)

        client = ClientDetails.objects.create(
            client_firstname="Timeline",
            client_lastname="Client",
        )
        transaction = TransactionLog.objects.create(
            client=client,
            action="Served",
            transaction_status="Served",
            transaction_type="License request",
        )
        other_transaction = TransactionLog.objects.create(
            client=client,
            action="Serving",
            transaction_status="Serving",
        )

        base_time = timezone.now() - timedelta(hours=1)
        ClientDetails.objects.filter(pk=client.pk).update(date_created=base_time)
        TransactionLog.objects.filter(pk=transaction.pk).update(
            created_at=base_time + timedelta(minutes=1)
        )
        TransactionLog.objects.filter(pk=other_transaction.pk).update(
            created_at=base_time + timedelta(minutes=5)
        )
        events = [
            ActivityLog.objects.create(
                action="CREATE",
                module="Kiosk",
                description="Client registered at kiosk.",
                client=client,
            ),
            ActivityLog.objects.create(
                user=user,
                action="FORWARDED",
                module="ClientTransactions",
                description="Forwarded to processor.",
                client=client,
                transaction=transaction,
            ),
            ActivityLog.objects.create(
                user=user,
                action="SERVING",
                module="TransactionLog",
                description="Processing started.",
                client=client,
                transaction=transaction,
            ),
            ActivityLog.objects.create(
                user=user,
                action="SERVING",
                module="TransactionLog",
                description="Unrelated transaction.",
                client=client,
                transaction=other_transaction,
            ),
            ActivityLog.objects.create(
                user=user,
                action="SERVE",
                module="TransactionLog",
                description="Transaction completed.",
                client=client,
                transaction=transaction,
            ),
        ]
        event_times = [
            base_time,
            base_time + timedelta(minutes=2),
            base_time + timedelta(minutes=3),
            base_time + timedelta(minutes=6),
            base_time + timedelta(minutes=4),
        ]
        for event, created_at in zip(events, event_times):
            ActivityLog.objects.filter(pk=event.pk).update(created_at=created_at)

        response = self.client.get(
            reverse("transaction_log_detail", args=[transaction.uid])
        )

        self.assertEqual(response.status_code, 200)
        log_data = response.json()["log"]
        self.assertEqual(log_data["transaction_type"], "License request")
        history = log_data["history"]
        self.assertEqual(
            [item["title"] for item in history],
            [
                "Registered at kiosk",
                "Forwarded to processor",
                "Processing started",
                "Transaction completed",
            ],
        )
        self.assertEqual(
            [item["icon"] for item in history],
            ["kiosk", "forward", "serving", "completed"],
        )


@override_settings(
    CHANNEL_LAYERS={
        "default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}
    },
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    },
)
class AcknowledgementReceiptTests(TestCase):
    def test_serving_transaction_returns_printable_acknowledgement_receipt(self):
        user = User.objects.create_user(
            username="processor",
            first_name="Pat",
            last_name="Processor",
        )
        AccountDetails.objects.create(user=user, role="SUPER_ADMIN")
        self.client.force_login(user)
        client = ClientDetails.objects.create(
            client_firstname="Receipt",
            client_lastname="Client",
            client_contact="09123456789",
        )

        response = self.client.post(
            reverse("serve_client", args=[client.pk]),
            data=json.dumps(
                {
                    "type": "Permit application",
                    "details": "Application details",
                    "remarks": "Completed",
                    "charter": "No",
                    "deficiency": "No",
                    "resolved": "Yes",
                    "form": "CSM",
                    "org_name": "",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        receipt_url = response.json()["receipt_url"]
        transaction = TransactionLog.objects.get(client=client)
        self.assertEqual(
            receipt_url,
            reverse("acknowledgement_receipt", args=[transaction.uid]),
        )

        receipt_response = self.client.get(receipt_url)

        self.assertEqual(receipt_response.status_code, 200)
        self.assertContains(receipt_response, "Permit application")
        self.assertContains(receipt_response, "Application details")
        self.assertContains(receipt_response, "Receipt Client")
        self.assertContains(receipt_response, "Pat Processor")
        self.assertContains(receipt_response, "window.print()")

    def test_pacd_completion_returns_receipt_and_records_pacd_officer(self):
        user = User.objects.create_user(
            username="pacd",
            first_name="Pat",
            last_name="PACD",
        )
        AccountDetails.objects.create(user=user, role="SUPER_ADMIN")
        self.client.force_login(user)
        client = ClientDetails.objects.create(
            client_firstname="PACD",
            client_lastname="Client",
        )
        transaction = TransactionLog.objects.create(
            client=client,
            action="Serving",
            transaction_type="Permit application",
            transaction_status="Serving",
        )

        response = self.client.post(
            reverse("transaction_log_update", args=[transaction.uid]),
            data=json.dumps(
                {
                    "action": "Served",
                    "transaction_status": "Served",
                    "transaction_type": "Permit application",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["receipt_url"],
            reverse("acknowledgement_receipt", args=[transaction.uid]),
        )
        transaction.refresh_from_db()
        self.assertEqual(transaction.pacd_officer_id, user.id)
        self.assertTrue(
            ActivityLog.objects.filter(transaction=transaction, action="SERVE").exists()
        )

        receipt_response = self.client.get(response.json()["receipt_url"])

        self.assertEqual(receipt_response.status_code, 200)
        self.assertContains(receipt_response, "Completed By")
        self.assertContains(receipt_response, "Pat PACD")

    def test_sub_admin_serving_creates_transaction_and_receipt(self):
        user = User.objects.create_user(username="subadmin")
        AccountDetails.objects.create(user=user, role="SUB_ADMIN")
        self.client.force_login(user)
        client = ClientDetails.objects.create(
            client_firstname="Sub",
            client_lastname="Admin",
        )

        response = self.client.post(
            reverse("serve_client", args=[client.pk]),
            data=json.dumps(
                {
                    "transactionId": "stale-form-value",
                    "type": "Clearance",
                    "details": "Clearance request",
                    "charter": "No",
                    "deficiency": "No",
                    "resolved": "Yes",
                }
            ),
            content_type="application/json",
        )

        self.assertEqual(response.status_code, 200)
        transaction = TransactionLog.objects.get(client=client)
        self.assertEqual(
            response.json()["receipt_url"],
            reverse("acknowledgement_receipt", args=[transaction.uid]),
        )


@override_settings(
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {
            "BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"
        },
    }
)
class ServiceManagementTests(TestCase):
    def setUp(self):
        user = User.objects.create_user(username="service-admin")
        AccountDetails.objects.create(user=user, role="SUPER_ADMIN")
        self.client.force_login(user)

    def test_service_page_displays_database_services_and_active_count(self):
        ServicesDetails.objects.create(
            service_name="Active Service",
            division="Records",
            is_active=True,
        )
        ServicesDetails.objects.create(
            service_name="Inactive Service",
            division="Records",
            is_active=False,
        )

        response = self.client.get(reverse("service_management"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Active Service")
        self.assertContains(response, "Inactive Service")
        self.assertEqual(response.context["active_count"], 1)
        self.assertEqual(response.context["total_count"], 2)

    def test_service_can_be_added_edited_and_activated_or_deactivated(self):
        add_response = self.client.post(
            reverse("service_management"),
            {
                "service_name": "Permit Request",
                "category": "External",
                "division": "Records",
                "unit": "Applications",
                "classification": "Simple",
                "type_transaction": "New",
                "processing_time_minutes": "30",
                "link": "",
                "is_active": "on",
            },
        )
        self.assertRedirects(add_response, reverse("service_management"))
        service = ServicesDetails.objects.get(service_name="Permit Request")
        self.assertEqual(service.processing_time.total_seconds(), 1800)
        self.assertTrue(service.is_active)

        edit_response = self.client.post(
            reverse("service_management"),
            {
                "service_id": service.pk,
                "service_name": "Updated Permit",
                "category": "Internal",
                "division": "Legal",
                "unit": "",
                "classification": "Complex",
                "type_transaction": "",
                "processing_time_minutes": "120",
                "link": "",
            },
        )
        self.assertRedirects(edit_response, reverse("service_management"))
        service.refresh_from_db()
        self.assertEqual(service.service_name, "Updated Permit")
        self.assertEqual(service.division, "Legal")
        self.assertEqual(service.processing_time.total_seconds(), 7200)
        self.assertFalse(service.is_active)

        toggle_response = self.client.post(
            reverse("service_management"),
            {"action": "toggle_status", "service_id": service.pk},
        )
        self.assertRedirects(toggle_response, reverse("service_management"))
        service.refresh_from_db()
        self.assertTrue(service.is_active)

    def test_available_services_api_excludes_inactive_services(self):
        division = Division.objects.create(name="Records")
        unit = Unit.objects.create(name="Applications")
        user = User.objects.create_user(username="service-staff")
        AccountDetails.objects.create(
            user=user,
            role="STAFF",
            division=division,
            unit=unit,
        )
        ServicesDetails.objects.create(
            service_name="Visible Service",
            division=division.name,
            unit=unit.name,
            is_active=True,
        )
        ServicesDetails.objects.create(
            service_name="Hidden Service",
            division=division.name,
            unit=unit.name,
            is_active=False,
        )

        self.client.force_login(user)
        response = self.client.get(reverse("available_services_api"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [service["name"] for service in response.json()["services"]],
            ["Visible Service"],
        )
