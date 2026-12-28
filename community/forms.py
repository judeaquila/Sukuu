import os

from django import forms
from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError

from .gifs import is_allowed_gif_url
from .models import (
    AUDIO_EXTENSIONS,
    IMAGE_EXTENSIONS,
    VIDEO_EXTENSIONS,
    Message,
)

DOCUMENT_EXTENSIONS = {
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "csv", "rtf", "zip",
}
ALLOWED_ATTACHMENT_EXTENSIONS = (
    IMAGE_EXTENSIONS | VIDEO_EXTENSIONS | AUDIO_EXTENSIONS | DOCUMENT_EXTENSIONS
)

MAX_ATTACHMENT_SIZE = 25 * 1024 * 1024  # 25 MB
MAX_VIDEO_SIZE = 50 * 1024 * 1024  # 50 MB
MAX_MESSAGE_LENGTH = 4000


class MessageForm(forms.ModelForm):
    """Validates a chat message: text, uploaded media, GIF or a reply."""

    body = forms.CharField(required=False, widget=forms.Textarea)
    gif_url = forms.CharField(required=False, max_length=600)

    class Meta:
        model = Message
        fields = ("body", "attachment", "gif_url", "reply_to")

    def __init__(self, *args, community=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.community = community
        if community is not None:
            self.fields["reply_to"].queryset = Message.objects.filter(community=community)
        else:
            self.fields["reply_to"].queryset = Message.objects.none()
        self.fields["reply_to"].required = False
        self.fields["attachment"].required = False

    def clean_body(self):
        body = (self.cleaned_data.get("body") or "").replace("\r\n", "\n").strip()
        if len(body) > MAX_MESSAGE_LENGTH:
            raise ValidationError(
                f"Messages can be up to {MAX_MESSAGE_LENGTH:,} characters."
            )
        return body

    def clean_attachment(self):
        upload = self.cleaned_data.get("attachment")
        if not upload:
            return upload
        ext = os.path.splitext(upload.name)[1].lstrip(".").lower()
        if ext not in ALLOWED_ATTACHMENT_EXTENSIONS:
            raise ValidationError(
                "That file type isn't supported. Send a photo, video, audio clip, "
                "PDF or document."
            )
        limit = MAX_VIDEO_SIZE if ext in VIDEO_EXTENSIONS else MAX_ATTACHMENT_SIZE
        if upload.size > limit:
            raise ValidationError(
                f"Files can be up to {limit // (1024 * 1024)} MB."
            )
        if ext in IMAGE_EXTENSIONS:
            try:
                image = Image.open(upload)
                image.verify()
            except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
                raise ValidationError(
                    "That image couldn't be read. Try a JPG, PNG, GIF or WebP."
                )
            finally:
                upload.seek(0)
        return upload

    def clean_gif_url(self):
        value = (self.cleaned_data.get("gif_url") or "").strip()
        if not value:
            return ""
        if not is_allowed_gif_url(value):
            raise ValidationError("That GIF isn't available. Pick one from the GIF library.")
        return value

    def clean(self):
        cleaned = super().clean()
        if not (cleaned.get("body") or cleaned.get("attachment") or cleaned.get("gif_url")):
            raise ValidationError("Write a message or attach something first.")
        return cleaned

    def save(self, commit=True):
        message = super().save(commit=False)
        message.community = self.community
        if message.attachment and not message.attachment_name:
            message.attachment_name = os.path.basename(message.attachment.name)[:255]
        if commit:
            message.save()
        return message
