from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_http_methods

from ..decorators import role_required
from ..models import ServicesDetails


FIELD_CLASSES = (
    "w-full border border-gray-300 dark:border-gray-600 dark:bg-gray-900 "
    "dark:text-white rounded-lg px-3 py-2.5 text-sm focus:ring-2 "
    "focus:ring-blue-600 focus:border-blue-600"
)


class ServiceDetailsForm(forms.ModelForm):
    processing_time_minutes = forms.IntegerField(
        min_value=1,
        initial=1440,
        label="Estimated processing time (minutes)",
    )

    class Meta:
        model = ServicesDetails
        fields = (
            "service_name",
            "category",
            "division",
            "unit",
            "classification",
            "type_transaction",
            "processing_time_minutes",
            "link",
            "is_active",
        )
        widgets = {
            "service_name": forms.TextInput(attrs={"class": FIELD_CLASSES}),
            "category": forms.Select(attrs={"class": FIELD_CLASSES}),
            "division": forms.TextInput(attrs={"class": FIELD_CLASSES}),
            "unit": forms.TextInput(attrs={"class": FIELD_CLASSES}),
            "classification": forms.Select(attrs={"class": FIELD_CLASSES}),
            "type_transaction": forms.TextInput(attrs={"class": FIELD_CLASSES}),
            "link": forms.TextInput(attrs={"class": FIELD_CLASSES}),
            "is_active": forms.CheckboxInput(
                attrs={
                    "class": (
                        "w-4 h-4 rounded border-gray-300 text-blue-700 "
                        "focus:ring-blue-600 dark:border-gray-600 dark:bg-gray-700"
                    )
                }
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service_name"].label = "Service name"
        self.fields["division"].label = "Office / Division"
        self.fields["unit"].required = False
        self.fields["processing_time_minutes"].widget.attrs.update(
            {"class": FIELD_CLASSES}
        )
        if self.instance.pk and self.instance.processing_time is not None:
            self.initial["processing_time_minutes"] = int(
                self.instance.processing_time.total_seconds() // 60
            )

    def save(self, commit=True):
        service = super().save(commit=False)
        service.processing_time = timedelta(
            minutes=self.cleaned_data["processing_time_minutes"]
        )
        if commit:
            service.save()
            self.save_m2m()
        return service


@login_required
@role_required("SUPER_ADMIN")
@require_http_methods(["GET", "POST"])
def service_management_page(request):
    if request.method == "POST":
        if request.POST.get("action") == "toggle_status":
            service = get_object_or_404(
                ServicesDetails, pk=request.POST.get("service_id")
            )
            service.is_active = not service.is_active
            service.save(update_fields=["is_active"])
            status = "active" if service.is_active else "inactive"
            messages.success(request, f"{service.service_name} is now {status}.")
            return redirect("service_management")

        service_id = request.POST.get("service_id")
        instance = (
            get_object_or_404(ServicesDetails, pk=service_id) if service_id else None
        )
        form = ServiceDetailsForm(request.POST, instance=instance)
        if form.is_valid():
            service = form.save()
            action = "updated" if instance else "added"
            messages.success(request, f"{service.service_name} successfully {action}.")
            return redirect("service_management")
        show_form = True
    else:
        instance = None
        if request.GET.get("edit"):
            instance = get_object_or_404(ServicesDetails, pk=request.GET["edit"])
        show_form = request.GET.get("add") == "1" or instance is not None
        form = ServiceDetailsForm(instance=instance)

    search = request.GET.get("q", "").strip()
    status_filter = request.GET.get("status", "")
    services = ServicesDetails.objects.all()
    if search:
        services = services.filter(
            Q(service_name__icontains=search)
            | Q(division__icontains=search)
            | Q(unit__icontains=search)
        )
    if status_filter == "active":
        services = services.filter(is_active=True)
    elif status_filter == "inactive":
        services = services.filter(is_active=False)

    return render(
        request,
        "pages/services.html",
        {
            "services": services.order_by("service_name", "pk"),
            "active_count": ServicesDetails.objects.filter(is_active=True).count(),
            "total_count": ServicesDetails.objects.count(),
            "search": search,
            "status_filter": status_filter,
            "form": form,
            "editing_service": instance,
            "show_form": show_form,
        },
    )
