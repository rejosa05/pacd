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
