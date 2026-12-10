from django.db import models

# Create your models here.
from django.db import models
from accounts.models import User
from doctors.models import PsychiatristProfile, TimeSlot

class Appointment(models.Model):
    SESSION_TYPE = (('FIRST', 'First Session'), ('FOLLOWUP', 'Follow-Up'))
    patient = models.ForeignKey(User, on_delete=models.CASCADE, related_name='appointments')
    doctor = models.ForeignKey(PsychiatristProfile, on_delete=models.CASCADE)
    slot = models.OneToOneField(TimeSlot, on_delete=models.CASCADE)
    session_type = models.CharField(max_length=10, choices=SESSION_TYPE)
    amount_paid = models.DecimalField(max_digits=8, decimal_places=2)
    is_paid = models.BooleanField(default=False)
    razorpay_order_id = models.CharField(max_length=100, blank=True)

class ClinicalNote(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name='clinical_note')
    diagnosis = models.TextField()
    medicines_and_dosage = models.TextField()
    medicine_end_date = models.DateField(help_text="Timeline till end of medicine intake")
    next_followup_datetime = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

class AnonymousReview(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE)
    doctor = models.ForeignKey(PsychiatristProfile, on_delete=models.CASCADE, related_name='reviews')
    stars = models.PositiveSmallIntegerField(choices=[(i, i) for i in range(1, 6)])
    comment = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
