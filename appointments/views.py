from decimal import Decimal
import razorpay
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.db.models import Q, Avg
from django.utils import timezone
from django.core.mail import send_mail
from django.conf import settings
from django.contrib import messages
from doctors.models import PsychiatristProfile, TimeSlot
from .models import Appointment, ClinicalNote, AnonymousReview

# 1. Patient Dashboard
@login_required
def patient_dashboard(request):
    if request.user.role != 'PATIENT':
        return redirect('doctor_dashboard')

    query = request.GET.get('q', '').strip()
    city = request.GET.get('city', '').strip()

    doctors = PsychiatristProfile.objects.annotate(avg_rating=Avg('reviews__stars')).prefetch_related('locations', 'slots')

    if query:
        doctors = doctors.filter(
            Q(full_name__icontains=query) | Q(specialties__icontains=query)
        ).distinct()

    if city:
        doctors = doctors.filter(
            Q(locations__city__icontains=city) | Q(locations__address__icontains=city)
        ).distinct()

    my_appointments = Appointment.objects.filter(
        patient=request.user, is_paid=True
    ).select_related('doctor', 'slot', 'clinical_note').order_by('-slot__date')

    return render(request, 'appointments/patient_dashboard.html', {
        'doctors': doctors,
        'my_appointments': my_appointments,
        'query': query,
        'city': city,
        'today': timezone.now().date(),
    })

# 2. Doctor Detail & Available Slots
@login_required
def doctor_detail(request, doctor_id):
    doctor = get_object_or_404(PsychiatristProfile, id=doctor_id)
    available_slots = doctor.slots.filter(
        is_booked=False, date__gte=timezone.now().date()
    ).select_related('location').order_by('date', 'start_time')

    is_followup = Appointment.objects.filter(
        patient=request.user, doctor=doctor, is_paid=True
    ).exists()

    base_fee = doctor.followup_session_fee if is_followup else doctor.first_session_fee
    online_prebook_amount = (base_fee * Decimal(doctor.online_prebook_percent)) / Decimal(100)
    reviews = doctor.reviews.all().order_by('-created_at')

    return render(request, 'appointments/doctor_detail.html', {
        'doctor': doctor,
        'available_slots': available_slots,
        'is_followup': is_followup,
        'base_fee': base_fee,
        'online_prebook_amount': round(online_prebook_amount, 2),
        'reviews': reviews,
    })

# 3. Book Slot & Process Pre-Booking Payment
@login_required
def book_slot(request, slot_id):
    slot = get_object_or_404(TimeSlot, id=slot_id, is_booked=False)
    doctor = slot.doctor

    is_followup = Appointment.objects.filter(
        patient=request.user, doctor=doctor, is_paid=True
    ).exists()

    session_type = 'FOLLOWUP' if is_followup else 'FIRST'
    base_fee = doctor.followup_session_fee if is_followup else doctor.first_session_fee

    if slot.mode == 'ONLINE':
        payable_amount = (base_fee * Decimal(doctor.online_prebook_percent)) / Decimal(100)
    else:
        payable_amount = base_fee

    payable_amount = round(payable_amount, 2)
    amount_paise = int(payable_amount * 100)  # Razorpay requires amount in paise

    client = razorpay.Client(auth=(settings.RAZORPAY_KEY_ID, settings.RAZORPAY_KEY_SECRET))

    # When Razorpay finishes payment and submits the hidden form:
    if request.method == 'POST':
        demo_mode = request.POST.get('demo_mode')

        if demo_mode == '1':
            order_id = f"order_DEMO_{timezone.now().strftime('%H%M%S')}"
        else:
            payment_id = request.POST.get('razorpay_payment_id')
            order_id = request.POST.get('razorpay_order_id')
            signature = request.POST.get('razorpay_signature')
            try:
                client.utility.verify_payment_signature({
                    'razorpay_order_id': order_id,
                    'razorpay_payment_id': payment_id,
                    'razorpay_signature': signature
                })
            except razorpay.errors.SignatureVerificationError:
                messages.error(request, "Payment verification failed. Please try again.")
                return redirect('doctor_detail', doctor_id=doctor.id)

        slot.is_booked = True
        slot.save()

        Appointment.objects.create(
            patient=request.user,
            doctor=doctor,
            slot=slot,
            session_type=session_type,
            amount_paid=payable_amount,
            is_paid=True,
            razorpay_order_id=order_id,
        )

        messages.success(request, f"Payment verified! Appointment confirmed with Dr. {doctor.full_name}.")
        return redirect('patient_dashboard')

        # messages.success(request, f"Payment verified! Appointment confirmed with Dr. {doctor.full_name}.")
        # return redirect('patient_dashboard')
        # try:
        #     # Verify cryptographic signature from Razorpay
        #     client.utility.verify_payment_signature({
        #         'razorpay_order_id': order_id,
        #         'razorpay_payment_id': payment_id,
        #         'razorpay_signature': signature
        #     })
        #
        #     slot.is_booked = True
        #     slot.save()
        #
        #     Appointment.objects.create(
        #         patient=request.user,
        #         doctor=doctor,
        #         slot=slot,
        #         session_type=session_type,
        #         amount_paid=payable_amount,
        #         is_paid=True,
        #         razorpay_order_id=order_id,
        #     )
        #
        #     messages.success(request, f"Payment verified! Appointment confirmed with Dr. {doctor.full_name}.")
        #     return redirect('patient_dashboard')
        #
        # except razorpay.errors.SignatureVerificationError:
        #     messages.error(request, "Payment verification failed. Please try again.")
        #     return redirect('doctor_detail', doctor_id=doctor.id)

    # GET request: Create a Razorpay Order before showing checkout page
    razorpay_order = client.order.create({
        "amount": amount_paise,
        "currency": "INR",
        "payment_capture": "1"
    })

    return render(request, 'appointments/confirm_booking.html', {
        'slot': slot,
        'doctor': doctor,
        'session_type': session_type,
        'payable_amount': payable_amount,
        'amount_paise': amount_paise,
        'razorpay_key': settings.RAZORPAY_KEY_ID,
        'razorpay_order_id': razorpay_order['id'],
    })

# 4. Doctor Adds Diagnostics, Medicine Timeline & Sends Follow-Up Email
@login_required
def add_clinical_note(request, appointment_id):
    appointment = get_object_or_404(Appointment, id=appointment_id, doctor__user=request.user)
    note = getattr(appointment, 'clinical_note', None)

    if request.method == 'POST':
        diagnosis = request.POST.get('diagnosis')
        medicines = request.POST.get('medicines_and_dosage')
        med_end_date = request.POST.get('medicine_end_date')
        next_followup = request.POST.get('next_followup_datetime') or None

        if note:
            note.diagnosis = diagnosis
            note.medicines_and_dosage = medicines
            note.medicine_end_date = med_end_date
            note.next_followup_datetime = next_followup
            note.save()
        else:
            note = ClinicalNote.objects.create(
                appointment=appointment,
                diagnosis=diagnosis,
                medicines_and_dosage=medicines,
                medicine_end_date=med_end_date,
                next_followup_datetime=next_followup,
            )

        followup_text = f"Next Follow-Up Scheduled: {next_followup}" if next_followup else "Follow-up as needed."
        send_mail(
            subject=f"MindCare - Session Notes & Follow-Up from Dr. {appointment.doctor.full_name}",
            message=(
                f"Hello {appointment.patient.patient_profile.full_name},\n\n"
                f"Diagnosis: {diagnosis}\n"
                f"Medicines & Dosage: {medicines}\n"
                f"Continue Medicines Until: {med_end_date}\n"
                f"{followup_text}\n\n"
                f"Log in to your MindCare dashboard anytime to view your medication timeline."
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[appointment.patient.email],
            fail_silently=True,
        )

        messages.success(request, "Clinical notes saved and follow-up email sent to patient!")
        return redirect('doctor_dashboard')

    return render(request, 'appointments/add_clinical_note.html', {
        'appointment': appointment,
        'note': note,
    })

# 5. Patient Submits Anonymous Star + Text Review
@login_required
def submit_review(request, appointment_id):
    appointment = get_object_or_404(Appointment, id=appointment_id, patient=request.user, is_paid=True)

    if hasattr(appointment, 'anonymousreview'):
        messages.info(request, "You have already reviewed this session.")
        return redirect('patient_dashboard')

    if request.method == 'POST':
        AnonymousReview.objects.create(
            appointment=appointment,
            doctor=appointment.doctor,
            stars=int(request.POST.get('stars')),
            comment=request.POST.get('comment'),
        )
        messages.success(request, "Thank you! Your anonymous review has been published.")
    return redirect('patient_dashboard')
