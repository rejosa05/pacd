from django.shortcuts import render
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from .models import ActivityLog

def kiosk(request):
    return render(request, 'pages/kiosk.html')

def dashboard(request):
    return render(request, 'pages/dashboard.html')

# def transaction(request):
#     return render(request, 'pages/transaction.html')

def logs(request):
    activity_logs = ActivityLog.objects.select_related("user", "client").order_by(
        "-created_at", "-pk"
    )
    page_obj = Paginator(activity_logs, 10).get_page(request.GET.get("page"))
    return render(request, "pages/logs.html", {"page_obj": page_obj})


def services(request):
    return render(request, 'pages/services.html')