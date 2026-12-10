from django.shortcuts import render

# Create your views here.
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, authenticate, logout
from django.contrib.auth.decorators import login_required
from django.core.mail import send_mail
from django.conf import settings
from django.contrib import messages
from .models import User, PatientProfile
from doctors.models import PsychiatristProfile

def register_view(request):
    if request.method == 'POST':
        role = request.POST.get('role')  # 'PATIENT' or 'PSYCHIATRIST'
        email = request.POST.get('email').strip().lower()
        password = request.POST.get('password')
        full_name = request.POST.get('full_name')
        age = request.POST.get('age')

        # --- UPDATED CHECK: Clean up unverified accounts so they can re-register ---
        existing_user = User.objects.filter(email=email).first()
        if existing_user:
            if existing_user.is_email_verified:
                messages.error(request, "An account with this email already exists.")
                return redirect('register')
            else:
                existing_user.delete()
        # ---------------------------------------------------------------------------

        # Create inactive user until OTP is verified
        user = User.objects.create_user(
            username=email,
            email=email,
            password=password,
            role=role,
            is_active=False
        )
        user.generate_otp()

        # Create the corresponding role profile
        if role == 'PATIENT':
            gender = request.POST.get('gender')
            PatientProfile.objects.create(
                user=user, full_name=full_name, age=age, gender=gender
            )
        elif role == 'PSYCHIATRIST':
            specialties = request.POST.get('specialties', '')
            PsychiatristProfile.objects.create(
                user=user, full_name=full_name, age=age, specialties=specialties
            )

        # Send OTP via Gmail
        send_mail(
            subject='PsychCircle - Verify Your Email OTP',
            message=f'Hello {full_name},\n\nYour 6-digit verification code is: {user.otp}\n\nWelcome to PsychCircle.',
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )

        request.session['verify_email'] = email
        messages.success(request, f"OTP sent to {email}. Please check your inbox.")
        return redirect('verify_otp')

    return render(request, 'accounts/register.html')



def verify_otp_view(request):
    email = request.session.get('verify_email')
    if not email:
        return redirect('register')

    user = get_object_or_404(User, email=email)

    if request.method == 'POST':
        entered_otp = request.POST.get('otp').strip()
        if user.otp == entered_otp:
            user.is_email_verified = True
            user.is_active = True
            user.otp = None
            user.save()

            login(request, user)
            del request.session['verify_email']
            messages.success(request, "Email verified! Welcome to MindCare.")
            return redirect('dashboard_redirect')
        else:
            messages.error(request, "Invalid OTP. Please try again.")

    return render(request, 'accounts/verify_otp.html', {'email': email})


def login_view(request):
    if request.method == 'POST':
        email = request.POST.get('email').strip().lower()
        password = request.POST.get('password')

        user = authenticate(request, username=email, password=password)
        if user is not None:
            login(request, user)
            return redirect('dashboard_redirect')
        else:
            messages.error(request, "Invalid email or password, or email not verified.")

    return render(request, 'accounts/login.html')


def logout_view(request):
    logout(request)
    return redirect('login')


@login_required
def dashboard_redirect(request):
    if request.user.role == 'PSYCHIATRIST':
        return redirect('doctor_dashboard')
    return redirect('patient_dashboard')
