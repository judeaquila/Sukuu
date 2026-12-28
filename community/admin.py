from django.contrib import admin

from .models import Community, Message, Notification


@admin.register(Community)
class CommunityAdmin(admin.ModelAdmin):
    list_display = ("name", "course", "created")
    search_fields = ("name", "course__title")


@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ("author", "community", "short_body", "is_pinned", "created")
    list_filter = ("is_pinned", "created")
    search_fields = ("body", "title", "author__email")
    raw_id_fields = ("reply_to", "review")

    @admin.display(description="Message")
    def short_body(self, obj):
        text = obj.title or obj.body or obj.attachment_filename or "—"
        return text[:60] + ("…" if len(text) > 60 else "")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "actor", "kind", "community", "is_read", "created")
    list_filter = ("kind", "is_read", "created")
    search_fields = ("recipient__email", "actor__email", "community__name", "excerpt")
    raw_id_fields = ("recipient", "actor", "community", "message")
    actions = ["mark_as_read"]

    @admin.action(description="Mark selected notifications as read")
    def mark_as_read(self, request, queryset):
        from django.utils import timezone

        updated = queryset.filter(is_read=False).update(is_read=True, read_at=timezone.now())
        self.message_user(request, f"Marked {updated} notification(s) as read.")
