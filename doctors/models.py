from datetime import timedelta
from django.db import models
from django.utils import timezone
from accounts.models import User
from django.contrib.auth.decorators import login_required

def default_trial_end():
    return timezone.now() + timedelta(days=5)


class PsychiatristProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='doctor_profile')
    full_name = models.CharField(max_length=100)
    age = models.PositiveIntegerField()
    specialties = models.CharField(max_length=255, help_text="e.g. Anxiety, Depression, ADHD")

    # Fees & Pre-booking percentage
    first_session_fee = models.DecimalField(max_digits=8, decimal_places=2, default=1000.00)
    followup_session_fee = models.DecimalField(max_digits=8, decimal_places=2, default=600.00)
    online_prebook_percent = models.PositiveIntegerField(default=30)

    # 5-Day Free Trial + Paid Subscription
    trial_ends_at = models.DateTimeField(default=default_trial_end)
    subscription_ends_at = models.DateTimeField(null=True, blank=True)

    @property
    def can_manage_slots(self):
        now = timezone.now()
        if now <= self.trial_ends_at:
            return True
        if self.subscription_ends_at and now <= self.subscription_ends_at:
            return True
        return False

    def __str__(self):
        return f"Dr. {self.full_name}"


class DoctorLocation(models.Model):
    doctor = models.ForeignKey(PsychiatristProfile, on_delete=models.CASCADE, related_name='locations')
    clinic_or_hospital_name = models.CharField(max_length=150)
    address = models.TextField()
    city = models.CharField(max_length=100)
    google_maps_url = models.URLField(blank=True, null=True, help_text="Paste Google Maps share link")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)

    def __str__(self):
        return f"{self.clinic_or_hospital_name} ({self.city})"


class TimeSlot(models.Model):
    MODE_CHOICES = (('ONLINE', 'Online'), ('OFFLINE', 'Offline'))
    doctor = models.ForeignKey(PsychiatristProfile, on_delete=models.CASCADE, related_name='slots')
    location = models.ForeignKey(DoctorLocation, on_delete=models.CASCADE, null=True, blank=True)
    mode = models.CharField(max_length=10, choices=MODE_CHOICES)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_booked = models.BooleanField(default=False)


class RateChangeRequest(models.Model):
    STATUS_CHOICES = (('PENDING', 'Pending'), ('APPROVED', 'Approved'), ('DENIED', 'Denied'))
    doctor = models.ForeignKey(PsychiatristProfile, on_delete=models.CASCADE)
    requested_first_fee = models.DecimalField(max_digits=8, decimal_places=2)
    requested_followup_fee = models.DecimalField(max_digits=8, decimal_places=2)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='PENDING')
    created_at = models.DateTimeField(auto_now_add=True)


class SubscriptionTransaction(models.Model):
    doctor = models.ForeignKey(PsychiatristProfile, on_delete=models.CASCADE, related_name='sub_transactions')
    plan_name = models.CharField(max_length=50)
    days_added = models.PositiveIntegerField()
    amount_paid = models.DecimalField(max_digits=8, decimal_places=2)
    razorpay_order_id = models.CharField(max_length=100)
    razorpay_payment_id = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

@login_required
def add_location(request):
    doctor = get_doctor_or_redirect(request)
    if request.method == 'POST':
        DoctorLocation.objects.create(
            doctor=doctor,
            clinic_or_hospital_name=request.POST.get('clinic_name'),
            address=request.POST.get('address'),
            city=request.POST.get('city'),
            google_maps_url=request.POST.get('google_maps_url', '').strip() or None,
        )
        messages.success(request, "Clinic/Hospital location added!")
    return redirect('doctor_dashboard')


@login_required
def request_rate_change(request):
    doctor = get_doctor_or_redirect(request)
    if request.method == 'POST':
        try:
            first_fee = float(request.POST.get('first_fee', 0))
            followup_fee = float(request.POST.get('followup_fee', 0))
        except ValueError:
            messages.error(request, "Please enter valid numbers for fees.")
            return redirect('doctor_dashboard')

        if first_fee <= 0 or followup_fee <= 0:
            messages.error(request, "Consultation fees must be greater than ₹0.")
            return redirect('doctor_dashboard')

        RateChangeRequest.objects.create(
            doctor=doctor,
            requested_first_fee=first_fee,
            requested_followup_fee=followup_fee,
        )
        messages.info(request, "Fee update request sent to Admin for approval.")
    return redirect('doctor_dashboard')

# Bonus: Allow Doctor to Remove an Unbooked Slot
@login_required
def delete_slot(request, slot_id):
    doctor = get_doctor_or_redirect(request)
    slot = get_object_or_404(TimeSlot, id=slot_id, doctor=doctor, is_booked=False)
    slot.delete()
    messages.success(request, "Open slot removed.")
    return redirect('doctor_dashboard')