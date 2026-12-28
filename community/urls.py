from django.urls import path

from . import notification_views, views

app_name = "community"

urlpatterns = [
    # Community directory and notification centre (must come before <slug>)
    path("groups/", views.community_groups, name="groups"),
    path("notifications/", notification_views.notifications_list, name="notifications"),
    path("notifications/feed/", notification_views.notification_feed, name="notification_feed"),
    path("notifications/read-all/", notification_views.notification_read_all, name="notifications_read_all"),
    path("notifications/<int:pk>/read/", notification_views.notification_read, name="notification_read"),
    path("<slug:course_slug>/", views.community, name="community"),
    path("<slug:course_slug>/send/", views.message_send, name="message_send"),
    path("<slug:course_slug>/messages/", views.message_poll, name="message_poll"),
    path("<slug:course_slug>/messages/<int:message_id>/like/", views.message_toggle_like, name="message_toggle_like"),
    path("<slug:course_slug>/messages/<int:message_id>/pin/", views.message_toggle_pin, name="message_toggle_pin"),
    path("<slug:course_slug>/messages/<int:message_id>/delete/", views.message_delete, name="message_delete"),
    path("<slug:course_slug>/gifs/", views.gif_search, name="gif_search"),
    # Legacy forum routes
    path("<slug:course_slug>/new/", views.post_create, name="post_create"),
    path("<slug:course_slug>/post/<int:post_id>/", views.post_detail, name="post_detail"),
    path("<slug:course_slug>/post/<int:post_id>/pin/", views.post_toggle_pin, name="post_toggle_pin"),
    path("<slug:course_slug>/post/<int:post_id>/like/", views.post_toggle_like, name="post_toggle_like"),
    path("<slug:course_slug>/post/<int:post_id>/comments/", views.comment_create, name="comment_create"),
]
