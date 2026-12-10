from django.db import models

# Create your models here.
from django.contrib.auth.models import AbstractUser
from django.db import models
import random

class User(AbstractUser):
    ROLE_CHOICES = (('PATIENT', 'Patient'), ('PSYCHIATRIST', 'Psychiatrist'))
    role = models.CharField(max_length=15, choices=ROLE_CHOICES)
    email = models.EmailField(unique=True)
    is_email_verified = models.BooleanField(default=False)
    otp = models.CharField(max_length=6, blank=True, null=True)

    def generate_otp(self):
        self.otp = str(random.randint(100000, 999999))
        self.save()

class PatientProfile(models.Model):
    GENDER_CHOICES = (('M', 'Male'), ('F', 'Female'), ('O', 'Other'))
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='patient_profile')
    full_name = models.CharField(max_length=100)
    age = models.PositiveIntegerField()
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES)
