from django.urls import path
from . import views

urlpatterns = [
    path('dashboard/', views.doctor_dashboard, name='doctor_dashboard'),
    path('add-location/', views.add_location, name='add_location'),
    path('generate-slots/', views.generate_slots, name='generate_slots'),
    path('request-rate/', views.request_rate_change, name='request_rate_change'),
    path('subscription/', views.subscription_plans, name='subscription_plans'),
    path('subscription/activate/<int:days>/', views.activate_subscription, name='activate_subscription'),
    path('delete-slot/<int:slot_id>/', views.delete_slot, name='delete_slot'),

]
