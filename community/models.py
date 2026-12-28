import os

from django.conf import settings
from django.db import models
from django.urls import reverse

from courses.models import Course

IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "gif", "webp"}
VIDEO_EXTENSIONS = {"mp4", "webm", "mov", "m4v"}
AUDIO_EXTENSIONS = {"mp3", "m4a", "wav", "ogg", "oga", "aac"}


class Community(models.Model):
    """Every course gets a private community. Only enrolled students and the
    course creator can view it and post."""

    course = models.OneToOneField(Course, on_delete=models.CASCADE, related_name="community")
    name = models.CharField(max_length=200)
    description = models.CharField(max_length=250, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.name


class Message(models.Model):
    """A group-chat message in a course community.

    Messages are chronological and can carry plain text, an uploaded
    attachment (image, video, audio or document), or a GIF picked from the
    GIF library. Legacy forum posts and comments are migrated into this model
    (comments become replies).
    """

    community = models.ForeignKey(Community, on_delete=models.CASCADE, related_name="messages")
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="community_messages"
    )
    # Optional headline kept for legacy posts and course-review mirrors.
    title = models.CharField(max_length=200, blank=True)
    body = models.TextField(blank=True)
    attachment = models.FileField(upload_to="community/%Y/%m/", blank=True, null=True)
    attachment_name = models.CharField(max_length=255, blank=True)
    gif_url = models.CharField(max_length=600, blank=True)
    reply_to = models.ForeignKey(
        "self", on_delete=models.SET_NULL, blank=True, null=True, related_name="replies"
    )
    is_pinned = models.BooleanField(default=False, help_text="Course creator can pin to the top")
    likes = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="liked_messages")
    # Set when a message is the community mirror of a course review.
    review = models.OneToOneField(
        "courses.Review", on_delete=models.CASCADE, blank=True, null=True,
        related_name="community_message",
    )
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created", "id"]

    def __str__(self):
        return self.title or self.body[:60] or self.attachment_filename or f"Message {self.pk}"

    @property
    def attachment_ext(self):
        if not self.attachment:
            return ""
        return os.path.splitext(self.attachment.name)[1].lstrip(".").lower()

    @property
    def kind(self):
        """What the bubble should render: text, image, video, audio, file or gif."""
        if self.gif_url:
            return "gif"
        ext = self.attachment_ext
        if not ext:
            return "text"
        if ext in IMAGE_EXTENSIONS:
            return "image"
        if ext in VIDEO_EXTENSIONS:
            return "video"
        if ext in AUDIO_EXTENSIONS:
            return "audio"
        if self.attachment:
            return "file"
        return "text"

    @property
    def is_image(self):
        return self.kind == "image"

    @property
    def is_video(self):
        return self.kind == "video"

    @property
    def is_audio(self):
        return self.kind == "audio"

    @property
    def is_gif(self):
        return self.kind == "gif"

    @property
    def attachment_filename(self):
        if self.attachment_name:
            return self.attachment_name
        if self.attachment:
            return os.path.basename(self.attachment.name)
        return ""

    @property
    def attachment_size(self):
        try:
            return self.attachment.size
        except (OSError, ValueError, AttributeError):
            return None

    @property
    def attachment_size_label(self):
        size = self.attachment_size
        if size is None:
            return ""
        if size < 1024:
            return f"{size} B"
        if size < 1024 * 1024:
            return f"{size / 1024:.0f} KB"
        return f"{size / (1024 * 1024):.1f} MB"

    @property
    def like_count(self):
        if hasattr(self, "like_total"):
            return self.like_total
        return self.likes.count()

    @property
    def is_emoji_only(self):
        """Short messages made only of emoji can be shown larger."""
        if self.title or self.attachment or self.gif_url:
            return False
        body = self.body.strip()
        if not body or len(body) > 12:
            return False
        return all(ord(ch) > 0x2100 or ch in "\ufe0f\u200d " for ch in body)

    def get_absolute_url(self):
        return f"{reverse('community:community', args=[self.community.course.slug])}#message-{self.pk}"


class Notification(models.Model):
    """An in-app alert for a user, currently raised when a new community
    message is sent by another member of one of their groups."""

    class Kind(models.TextChoices):
        COMMUNITY_MESSAGE = "community_message", "New community message"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name="sent_notifications",
    )
    kind = models.CharField(
        max_length=32, choices=Kind.choices, default=Kind.COMMUNITY_MESSAGE
    )
    community = models.ForeignKey(
        Community, on_delete=models.CASCADE, null=True, blank=True, related_name="notifications"
    )
    message = models.ForeignKey(
        Message, on_delete=models.SET_NULL, null=True, blank=True, related_name="notifications"
    )
    excerpt = models.CharField(max_length=200, blank=True)
    is_read = models.BooleanField(default=False)
    read_at = models.DateTimeField(null=True, blank=True)
    created = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created", "-id"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "created"]),
        ]

    def __str__(self):
        return f"{self.actor_display} → {self.recipient}: {self.excerpt or self.kind}"

    @property
    def actor_display(self):
        if not self.actor:
            return "Someone"
        return self.actor.full_name or self.actor.email or "Someone"

    @property
    def community_name(self):
        return self.community.name if self.community_id else "a community group"

    def get_absolute_url(self):
        if self.message_id:
            try:
                return self.message.get_absolute_url()
            except Message.DoesNotExist:
                pass
        if self.community_id and self.community.course_id:
            return reverse("community:community", args=[self.community.course.slug])
        return reverse("community:notifications")
