from django.urls import path

from . import views

app_name = "console"

urlpatterns = [
    path("", views.overview, name="overview"),
    path("users/", views.users, name="users"),
    path("users/<int:pk>/set-role/", views.user_set_role, name="user_set_role"),
    path("users/<int:pk>/toggle-active/", views.user_toggle_active, name="user_toggle_active"),
    path("users/<int:pk>/delete/", views.user_delete, name="user_delete"),
    path("courses/", views.courses, name="courses"),
    path("courses/<int:pk>/set-status/", views.course_set_status, name="course_set_status"),
    path("courses/<int:pk>/delete/", views.course_delete, name="course_delete"),
    path("payouts/", views.payouts, name="payouts"),
    path("payouts/<int:pk>/action/", views.payout_action, name="payout_action"),
    path("payouts/<int:pk>/retry/", views.payout_retry, name="payout_retry"),
    path("sales/", views.sales, name="sales"),
    path("reviews/", views.reviews, name="reviews"),
    path("reviews/<int:pk>/toggle-feature/", views.review_toggle_feature, name="review_toggle_feature"),
    path("reviews/<int:pk>/delete/", views.review_delete, name="review_delete"),
    path("testimonials/", views.testimonials, name="testimonials"),
    path("testimonials/<int:pk>/action/", views.testimonial_action, name="testimonial_action"),
]
