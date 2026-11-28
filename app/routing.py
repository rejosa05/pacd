from django.urls import re_path
from .consumers import (
    DashboardConsumer,
    TransactionLogConsumer,
    UserManagementConsumer,
    QueueConsumer,
)

websocket_urlpatterns = [
    re_path(r"ws/user-management/$", UserManagementConsumer.as_asgi()),
    re_path(r"ws/queue-display/$", QueueConsumer.as_asgi()),
    re_path(r"ws/transaction-logs/$", TransactionLogConsumer.as_asgi()),
    re_path(r"ws/dashboard/$", DashboardConsumer.as_asgi()),
]