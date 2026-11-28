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
