from django.contrib import admin

# Register your models here.
from django.contrib import admin
from .models import PsychiatristProfile, DoctorLocation, TimeSlot, RateChangeRequest

@admin.action(description="Approve selected rate requests and update doctor fees")
def approve_rate_requests(modeladmin, request, queryset):
    for req in queryset.filter(status='PENDING'):
        doctor = req.doctor
        doctor.first_session_fee = req.requested_first_fee
        doctor.followup_session_fee = req.requested_followup_fee
        doctor.save()
        req.status = 'APPROVED'
        req.save()

@admin.action(description="Deny selected rate requests")
def deny_rate_requests(modeladmin, request, queryset):
    queryset.filter(status='PENDING').update(status='DENIED')

@admin.register(RateChangeRequest)
class RateChangeRequestAdmin(admin.ModelAdmin):
    list_display = ('doctor', 'requested_first_fee', 'requested_followup_fee', 'status', 'created_at')
    list_filter = ('status',)
    actions = [approve_rate_requests, deny_rate_requests]

admin.site.register(PsychiatristProfile)
admin.site.register(DoctorLocation)
admin.site.register(TimeSlot)
