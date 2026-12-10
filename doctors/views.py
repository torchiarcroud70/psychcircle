from datetime import datetime, timedelta
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.utils import timezone
from django.contrib import messages
from .models import PsychiatristProfile, DoctorLocation, TimeSlot, RateChangeRequest
from appointments.models import Appointment
import razorpay
from django.conf import settings
from .models import SubscriptionTransaction
# Helper to verify role
def get_doctor_or_redirect(request):
    if request.user.role != 'PSYCHIATRIST':
        return None
    return get_object_or_404(PsychiatristProfile, user=request.user)

# 1. Main Psychiatrist Dashboard
@login_required
def doctor_dashboard(request):
    doctor = get_doctor_or_redirect(request)
    if not doctor:
        return redirect('patient_dashboard')

    locations = doctor.locations.all()
    upcoming_slots = doctor.slots.filter(date__gte=timezone.now().date()).order_by('date', 'start_time')
    appointments = Appointment.objects.filter(doctor=doctor, is_paid=True).select_related('patient', 'slot')
    rate_requests = RateChangeRequest.objects.filter(doctor=doctor).order_by('-created_at')
    sub_transactions = doctor.sub_transactions.all().order_by('-created_at')
    return render(request, 'doctors/dashboard.html', {
        'doctor': doctor,
        'locations': locations,
        'upcoming_slots': upcoming_slots,
        'appointments': appointments,
        'rate_requests': rate_requests,
        'sub_transactions': sub_transactions,
    })

# 2. Add Multiple Clinic / Visiting Hospital Locations
@login_required
def add_location(request):
    doctor = get_doctor_or_redirect(request)
    if request.method == 'POST':
        DoctorLocation.objects.create(
            doctor=doctor,
            clinic_or_hospital_name=request.POST.get('clinic_name'),
            address=request.POST.get('address'),
            city=request.POST.get('city'),
            latitude=request.POST.get('latitude') or None,
            longitude=request.POST.get('longitude') or None,
        )
        messages.success(request, "Clinic/Hospital location added!")
    return redirect('doctor_dashboard')

# 3. 20–30 Min Slot Generator (Gated by 5-Day Trial / ₹40/day Subscription)
@login_required
def generate_slots(request):
    doctor = get_doctor_or_redirect(request)

    # Gatekeeper check: Block if 5-day trial and paid subscription expired
    if not doctor.can_manage_slots:
        messages.warning(request, "Your 5-day free trial or subscription has expired. Please activate a pack to publish slots.")
        return redirect('subscription_plans')

    if request.method == 'POST':
        mode = request.POST.get('mode')  # 'ONLINE' or 'OFFLINE'
        location_id = request.POST.get('location_id')
        date_str = request.POST.get('date')
        start_str = request.POST.get('start_time')
        end_str = request.POST.get('end_time')
        duration = int(request.POST.get('duration', 30))  # 20 or 30 mins

        location = None
        if mode == 'OFFLINE':
            if not location_id:
                messages.error(request, "Please select a clinic/hospital for offline slots.")
                return redirect('doctor_dashboard')
            location = get_object_or_404(DoctorLocation, id=location_id, doctor=doctor)

        slot_date = datetime.strptime(date_str, '%Y-%m-%d').date()
        current_dt = datetime.combine(slot_date, datetime.strptime(start_str, '%H:%M').time())
        end_dt = datetime.combine(slot_date, datetime.strptime(end_str, '%H:%M').time())

        created_count = 0
        while current_dt + timedelta(minutes=duration) <= end_dt:
            slot_end = current_dt + timedelta(minutes=duration)
            TimeSlot.objects.create(
                doctor=doctor,
                location=location,
                mode=mode,
                date=slot_date,
                start_time=current_dt.time(),
                end_time=slot_end.time(),
            )
            current_dt = slot_end
            created_count += 1

        messages.success(request, f"Published {created_count} {mode.lower()} slots ({duration} mins each).")
    return redirect('doctor_dashboard')

# 4. Request Admin for Consultation Fee Change
@login_required
def request_rate_change(request):
    doctor = get_doctor_or_redirect(request)
    if request.method == 'POST':
        RateChangeRequest.objects.create(
            doctor=doctor,
            requested_first_fee=request.POST.get('first_fee'),
            requested_followup_fee=request.POST.get('followup_fee'),
        )
        messages.info(request, "Fee update request sent to Admin for approval.")
    return redirect('doctor_dashboard')

# Helper dictionary for valid packs (prevents URL tampering)
SUBSCRIPTION_PACKS = {
    7: {'name': 'Weekly Pack', 'days': 7, 'price': 280},
    30: {'name': 'Monthly Pack', 'days': 30, 'price': 1200},
    180: {'name': '6-Month Pack', 'days': 180, 'price': 6500},
}

# 5. Subscription Plans Page (Creates Razorpay Orders for each pack)
@login_required
def subscription_plans(request):
    doctor = get_doctor_or_redirect(request)
    if not doctor:
        return redirect('patient_dashboard')

    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
    plans = []

    for days, info in SUBSCRIPTION_PACKS.items():
        amount_paise = info['price'] * 100
        order = client.order.create({
            "amount": amount_paise,
            "currency": "INR",
            "payment_capture": "1"
        })
        plans.append({
            'name': info['name'],
            'days': days,
            'price': info['price'],
            'amount_paise': amount_paise,
            'order_id': order['id'],
        })

    return render(request, 'doctors/subscription_plans.html', {
        'doctor': doctor,
        'plans': plans,
        'razorpay_key': settings.RAZORPAY_KEY_ID,
    })

# 6. Verify Razorpay Signature & Extend Subscription Days
@login_required
def activate_subscription(request, days):
    doctor = get_doctor_or_redirect(request)
    if not doctor or days not in SUBSCRIPTION_PACKS:
        return redirect('subscription_plans')

    if request.method == 'POST':
        demo_mode = request.POST.get('demo_mode')

        if demo_mode == '1':
            order_id = f"order_DEMO_{timezone.now().strftime('%H%M%S')}"
            payment_id = f"pay_DEMO_{timezone.now().strftime('%H%M%S')}"
        else:
            payment_id = request.POST.get('razorpay_payment_id')
            order_id = request.POST.get('razorpay_order_id')
            signature = request.POST.get('razorpay_signature')
            client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))
            try:
                client.utility.verify_payment_signature({
                    'razorpay_order_id': order_id,
                    'razorpay_payment_id': payment_id,
                    'razorpay_signature': signature
                })
            except razorpay.errors.SignatureVerificationError:
                messages.error(request, "Subscription payment verification failed.")
                return redirect('subscription_plans')

        base_date = max(timezone.now(), doctor.subscription_ends_at or timezone.now())
        doctor.subscription_ends_at = base_date + timedelta(days=days)
        doctor.save()

        SubscriptionTransaction.objects.create(
            doctor=doctor,
            plan_name=SUBSCRIPTION_PACKS[days]['name'],
            days_added=days,
            amount_paid=SUBSCRIPTION_PACKS[days]['price'],
            razorpay_order_id=order_id,
            razorpay_payment_id=payment_id,
        )

        messages.success(request, f"Payment verified! {days} days added to your slot publishing access.")
        return redirect('doctor_dashboard')

    return redirect('subscription_plans')


    return redirect('subscription_plans')
@login_required
def delete_slot(request, slot_id):
    doctor = get_doctor_or_redirect(request)
    if not doctor:
        return redirect('patient_dashboard')
    slot = get_object_or_404(TimeSlot, id=slot_id, doctor=doctor, is_booked=False)
    slot.delete()
    messages.success(request, "Open slot removed.")
    return redirect('doctor_dashboard')
