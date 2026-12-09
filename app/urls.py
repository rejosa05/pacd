from django.urls import path


from .views_ import (
    all_transactions,
    client_transactions,
    user_management,
    client_kiosk,
    que_display,
    dashboard,
    loginViews,
    service_management,
)

urlpatterns = [
    path(
        "services",
        service_management.service_management_page,
        name="service_management",
    ),
    path(
        "transaction", all_transactions.transaction_logs_page, name="transaction_logs"
    ),
    path(
        "api/transaction-logs/",
        all_transactions.transaction_logs_api,
        name="transaction_logs_api",
    ),
    path(
        "api/transaction-logs/<uuid:uid>/",
        all_transactions.transaction_log_detail,
        name="transaction_log_detail",
    ),
    path(
        "acknowledgement/<uuid:uid>/",
        all_transactions.acknowledgement_receipt,
        name="acknowledgement_receipt",
    ),
    path(
        "api/transaction-logs/<uuid:uid>/update/",
        all_transactions.transaction_log_update,
        name="transaction_log_update",
    ),
    path(
        "api/transaction-logs/<uuid:uid>/delete/",
        all_transactions.transaction_log_delete,
        name="transaction_log_delete",
    ),
    path(
        "client_transactions",
        client_transactions.client_transaction_page,
        name="client_transactions",
    ),
    path(
        "user_management", user_management.user_management_page, name="user_management"
    ),
    path("client_kiosk", client_kiosk.client_register_page, name="client_kiosk"),
    path(
        "client_kiosk/register/",
        client_kiosk.register_client,
        name="client_kiosk_register",
    ),
    path("display", que_display.que_display_page, name="display"),
    path("api/display-queue/", que_display.display_queue_api, name="display_queue_api"),
    path(
        "api/clients-list/",
        client_transactions.clients_list_api,
        name="clients_list_api",
    ),
    path(
        "api/client/<int:client_id>",
        client_transactions.get_client,
        name="api_get_client",
    ),
    path(
        "api/client/<int:client_id>/update/",
        client_transactions.update_client,
        name="update_client",
    ),
    path(
        "api/client/<int:client_id>/serve/",
        client_transactions.serve_client,
        name="serve_client",
    ),  # admin
    path(
        "api/client/<int:client_id>/forward/",
        client_transactions.forward_client,
        name="forward_client",
    ),
    path(
        "api/client/<int:client_id>/serving/",
        client_transactions.serving_client,
        name="serving_client",
    ),
    path(
        "api/client/<int:record_id>/skip/",
        client_transactions.skip_client,
        name="skip_client",
    ),
    path("api/divisions/", client_transactions.divisions_api, name="divisions_api"),
    path("api/units/", client_transactions.units_api, name="units_api"),
    path(
        "api/services/available/",
        client_transactions.available_services_api,
        name="available_services_api",
    ),
    path("dashboard", dashboard.dashboard_page, name="dashboard"),
    path(
        "api/dashboard/",
        dashboard.dashboard_data_api,
        name="dashboard_data_api",
    ),
    path("performance", dashboard.performance_page, name="performance"),
    path("", loginViews.loginView, name="index"),
    path(
        "api/organizations/",
        client_transactions.organizations_api,
        name="organizations_api",
    ),
    path(
        "api/organizations/create/",
        client_transactions.create_organization,
        name="create_organization",
    ),
]
