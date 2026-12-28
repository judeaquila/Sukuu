from .notifications import notification_menu_context


def community_notifications(request):
    """Expose the notification bell state to every template."""
    return notification_menu_context(request.user)
