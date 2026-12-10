from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.patient_dashboard, name='patient_dashboard'),
    path('doctor/<int:doctor_id>/', views.doctor_detail, name='doctor_detail'),
    path('book/<int:slot_id>/', views.book_slot, name='book_slot'),
    path('clinical-note/<int:appointment_id>/', views.add_clinical_note, name='add_clinical_note'),
    path('review/<int:appointment_id>/', views.submit_review, name='submit_review'),
]
