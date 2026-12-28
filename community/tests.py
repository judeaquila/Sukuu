import json
import os
import shutil
import tempfile
from datetime import timedelta
from io import BytesIO
from unittest.mock import MagicMock, patch

import requests
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from courses.models import Course, Enrollment, Review

from .gifs import is_allowed_gif_url, local_gif_results, search_gifs
from .models import Community, Message, Notification
from .notifications import notify_community_message
from .templatetags.community_extras import chat_day, chat_text
from .utils import chat_day_label

User = get_user_model()


def make_png(color="red"):
    buffer = BytesIO()
    Image.new("RGB", (16, 16), color).save(buffer, format="PNG")
    return buffer.getvalue()


class CommunityChatTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="chat-creator@test.gh", password="pw", full_name="Chat Creator",
            role=User.Role.CREATOR,
        )
        cls.student = User.objects.create_user(
            email="chat-student@test.gh", password="pw", full_name="Chat Student",
        )
        cls.other_student = User.objects.create_user(
            email="chat-other@test.gh", password="pw", full_name="Other Student",
        )
        cls.outsider = User.objects.create_user(
            email="chat-outsider@test.gh", password="pw", full_name="Outsider",
        )
        cls.course = Course.objects.create(
            creator=cls.creator,
            title="Community Chat Course",
            summary="Learn to chat",
            status=Course.Status.PUBLISHED,
        )
        cls.community, _ = Community.objects.get_or_create(
            course=cls.course,
            defaults={"name": "Community Chat Course — Community", "description": "Chat here"},
        )
        Enrollment.objects.create(user=cls.student, course=cls.course, is_active=True)
        Enrollment.objects.create(user=cls.other_student, course=cls.course, is_active=True)

        now = timezone.now()
        cls.first = Message.objects.create(
            community=cls.community, author=cls.student, body="Hello group"
        )
        cls.second = Message.objects.create(
            community=cls.community, author=cls.creator, body="Welcome to the chat"
        )
        cls.third = Message.objects.create(
            community=cls.community, author=cls.other_student, body="Glad to be here"
        )
        Message.objects.filter(pk=cls.first.pk).update(created=now - timedelta(days=1))
        Message.objects.filter(pk=cls.second.pk).update(created=now - timedelta(hours=2))
        Message.objects.filter(pk=cls.third.pk).update(created=now - timedelta(hours=1))

        cls.other_course = Course.objects.create(
            creator=cls.creator,
            title="Another Chat Course",
            summary="Another community",
            status=Course.Status.PUBLISHED,
        )
        cls.other_community, _ = Community.objects.get_or_create(
            course=cls.other_course,
            defaults={"name": "Another Chat Course — Community"},
        )
        cls.other_message = Message.objects.create(
            community=cls.other_community, author=cls.creator, body="Other course secret"
        )

    def setUp(self):
        super().setUp()
        self.media_dir = tempfile.mkdtemp(prefix="learnsasa-community-")
        self.settings_override = override_settings(MEDIA_ROOT=self.media_dir)
        self.settings_override.enable()
        self.addCleanup(self.settings_override.disable)
        self.addCleanup(shutil.rmtree, self.media_dir, ignore_errors=True)
        self.client.force_login(self.student)

    def ajax(self, method, url, data=None, **extra):
        extra["HTTP_X_REQUESTED_WITH"] = "XMLHttpRequest"
        return getattr(self.client, method)(url, data or {}, **extra)

    # ------------------------------------------------------------------
    # Access control
    # ------------------------------------------------------------------
    def test_community_page_redirects_outsiders(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse("community:community", args=[self.course.slug]))
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.url, reverse("courses:course_detail", args=[self.course.slug]))

    def test_send_endpoint_blocks_outsiders_with_json(self):
        self.client.force_login(self.outsider)
        before = Message.objects.count()
        response = self.ajax(
            "post", reverse("community:message_send", args=[self.course.slug]), {"body": "Sneaky"}
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(response.json()["ok"])
        self.assertEqual(Message.objects.count(), before)

    def test_gif_endpoint_blocks_outsiders(self):
        self.client.force_login(self.outsider)
        response = self.ajax("get", reverse("community:gif_search", args=[self.course.slug]))
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["results"], [])

    # ------------------------------------------------------------------
    # Chat page rendering
    # ------------------------------------------------------------------
    def test_chat_page_renders_modern_group_chat_interface(self):
        response = self.client.get(reverse("community:community", args=[self.course.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="chat-app"')
        self.assertContains(response, "chat-wall")
        self.assertContains(response, 'id="chat-form"')
        self.assertContains(response, 'id="chat-file"')
        self.assertContains(response, 'id="chat-emoji-btn"')
        self.assertContains(response, 'id="chat-gif-btn"')
        self.assertContains(response, 'id="emoji-picker"')
        self.assertContains(response, 'id="gif-picker"')
        self.assertContains(response, 'id="delete-modal"')
        self.assertContains(response, "community-chat.js")
        self.assertContains(response, "Private group · 3 members")
        self.assertContains(response, "Hello group")
        self.assertContains(response, "Welcome to the chat")
        self.assertContains(response, "Glad to be here")
        self.assertNotContains(response, "Other course secret")
        self.assertNotContains(response, "New post")
        # Chat messages must not shadow Django's framework messages (toasts).
        self.assertNotContains(response, "fixed top-5")
        # The student's own message is right-aligned, others are not.
        own_article = response.content.decode().split(f'data-message-id="{self.first.pk}"')[1].split("</article>")[0]
        self.assertIn("justify-end", own_article)
        # Existing messages from different days produce a day separator.
        self.assertContains(response, "chat-day")
        self.assertContains(response, "Yesterday")

    # ------------------------------------------------------------------
    # Sending messages
    # ------------------------------------------------------------------
    def test_send_text_message_json_and_linkify(self):
        url = reverse("community:message_send", args=[self.course.slug])
        response = self.ajax("post", url, {"body": "Check https://example.com today\nThanks!"})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        html = data["message"]["html"]
        self.assertIn("Check ", html)
        self.assertIn('href="https://example.com"', html)
        self.assertIn('rel="noopener noreferrer nofollow"', html)
        self.assertIn("<br>Thanks!", html)
        message = Message.objects.get(pk=data["message"]["id"])
        self.assertEqual(message.author, self.student)
        self.assertEqual(message.community, self.community)
        self.assertTrue(message.body.startswith("Check https://example.com"))
        self.assertEqual(data["last_id"], message.pk)

    def test_send_escapes_html_and_script(self):
        url = reverse("community:message_send", args=[self.course.slug])
        response = self.ajax("post", url, {"body": "<script>alert(1)</script> safe"})
        self.assertEqual(response.status_code, 200)
        html = response.json()["message"]["html"]
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_send_requires_content(self):
        url = reverse("community:message_send", args=[self.course.slug])
        before = Message.objects.count()
        response = self.ajax("post", url, {"body": "   "})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()["ok"])
        self.assertIn("Write a message", response.json()["error"])
        self.assertEqual(Message.objects.count(), before)

    def test_send_rejects_overlong_message(self):
        url = reverse("community:message_send", args=[self.course.slug])
        response = self.ajax("post", url, {"body": "x" * 4001})
        self.assertEqual(response.status_code, 400)
        self.assertIn("4,000", response.json()["error"])

    def test_send_non_ajax_redirects_to_message_anchor(self):
        url = reverse("community:message_send", args=[self.course.slug])
        response = self.client.post(url, {"body": "No JS message"})
        message = Message.objects.get(body="No JS message")
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.endswith(f"#message-{message.pk}"))

    def test_reply_to_same_community_and_rejects_other_community(self):
        url = reverse("community:message_send", args=[self.course.slug])
        response = self.ajax("post", url, {"body": "Replying now", "reply_to": self.first.pk})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("Hello group", data["message"]["html"])
        reply = Message.objects.get(pk=data["message"]["id"])
        self.assertEqual(reply.reply_to_id, self.first.pk)

        response = self.ajax("post", url, {"body": "Wrong parent", "reply_to": self.other_message.pk})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Message.objects.filter(body="Wrong parent").exists())

    # ------------------------------------------------------------------
    # Media attachments
    # ------------------------------------------------------------------
    def test_send_image_attachment(self):
        url = reverse("community:message_send", args=[self.course.slug])
        upload = SimpleUploadedFile("photo.png", make_png(), content_type="image/png")
        response = self.ajax("post", url, {"body": "Look at this", "attachment": upload})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        message = Message.objects.get(pk=data["message"]["id"])
        self.assertEqual(message.kind, "image")
        self.assertEqual(message.attachment_name, "photo.png")
        self.assertTrue(message.attachment.name.startswith("community/"))
        self.assertIn(f'src="{message.attachment.url}"', data["message"]["html"])
        self.assertIn("photo.png", data["message"]["html"])
        self.assertTrue(os.path.exists(message.attachment.path))

    def test_send_video_and_document_attachments(self):
        url = reverse("community:message_send", args=[self.course.slug])
        video = SimpleUploadedFile("clip.mp4", b"\x00\x00\x00\x18ftypmp42", content_type="video/mp4")
        response = self.ajax("post", url, {"attachment": video})
        self.assertEqual(response.status_code, 200)
        video_message = Message.objects.get(pk=response.json()["message"]["id"])
        self.assertEqual(video_message.kind, "video")
        self.assertIn("<video controls", response.json()["message"]["html"])

        document = SimpleUploadedFile("notes.pdf", b"%PDF-1.4 test", content_type="application/pdf")
        response = self.ajax("post", url, {"attachment": document})
        self.assertEqual(response.status_code, 200)
        doc_message = Message.objects.get(pk=response.json()["message"]["id"])
        self.assertEqual(doc_message.kind, "file")
        html = response.json()["message"]["html"]
        self.assertIn("download", html)
        self.assertIn("notes.pdf", html)

    def test_rejects_unsafe_attachment_types(self):
        url = reverse("community:message_send", args=[self.course.slug])
        for filename in ("evil.html", "evil.svg", "evil.exe", "evil.js"):
            upload = SimpleUploadedFile(filename, b"<script>alert(1)</script>")
            response = self.ajax("post", url, {"attachment": upload})
            self.assertEqual(response.status_code, 400, filename)
            self.assertFalse(response.json()["ok"])
        self.assertFalse(Message.objects.filter(attachment__gt="").exists())

    def test_rejects_fake_image(self):
        url = reverse("community:message_send", args=[self.course.slug])
        upload = SimpleUploadedFile("fake.png", b"not really an image", content_type="image/png")
        response = self.ajax("post", url, {"attachment": upload})
        self.assertEqual(response.status_code, 400)
        self.assertIn("image", response.json()["error"].lower())

    def test_attachment_size_limit(self):
        url = reverse("community:message_send", args=[self.course.slug])
        upload = SimpleUploadedFile("big.pdf", b"x" * 11, content_type="application/pdf")
        with patch("community.forms.MAX_ATTACHMENT_SIZE", 10):
            response = self.ajax("post", url, {"attachment": upload})
        self.assertEqual(response.status_code, 400)
        self.assertIn("up to", response.json()["error"])

    # ------------------------------------------------------------------
    # GIFs
    # ------------------------------------------------------------------
    def test_send_local_gif_url(self):
        url = reverse("community:message_send", args=[self.course.slug])
        gif = local_gif_results()[0]
        response = self.ajax("post", url, {"gif_url": gif["url"]})
        self.assertEqual(response.status_code, 200)
        data = response.json()
        message = Message.objects.get(pk=data["message"]["id"])
        self.assertEqual(message.kind, "gif")
        self.assertEqual(message.gif_url, gif["url"])
        self.assertIn(f'src="{gif["url"]}"', data["message"]["html"])

    def test_rejects_external_gif_url(self):
        url = reverse("community:message_send", args=[self.course.slug])
        response = self.ajax("post", url, {"gif_url": "https://evil.example/anim.gif"})
        self.assertEqual(response.status_code, 400)
        self.assertIn("GIF", response.json()["error"])
        self.assertFalse(Message.objects.filter(gif_url__contains="evil.example").exists())

    def test_allowed_gif_url_validation(self):
        local = local_gif_results()[0]["url"]
        self.assertTrue(is_allowed_gif_url(local))
        self.assertTrue(is_allowed_gif_url("https://media.giphy.com/media/abc/giphy.gif"))
        self.assertTrue(is_allowed_gif_url("https://media2.giphy.com/media/abc/giphy.webp?cid=1"))
        self.assertFalse(is_allowed_gif_url("http://media.giphy.com/media/abc/giphy.gif"))
        self.assertFalse(is_allowed_gif_url("https://evil.example/anim.gif"))
        self.assertFalse(is_allowed_gif_url("https://evilgiphy.com/media/abc/giphy.gif"))
        self.assertFalse(is_allowed_gif_url("https://media.giphy.com/media/abc/script.html"))
        self.assertFalse(is_allowed_gif_url(""))
        self.assertFalse(is_allowed_gif_url("javascript:alert(1)"))

    def test_gif_endpoint_returns_local_catalog_and_filters(self):
        url = reverse("community:gif_search", args=[self.course.slug])
        response = self.ajax("get", url)
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["provider"], "local")
        self.assertEqual(len(data["results"]), len(local_gif_results()))
        self.assertTrue(all(item["url"].startswith("/static/img/community-gifs/") for item in data["results"]))

        response = self.ajax("get", url + "?q=laugh")
        results = response.json()["results"]
        self.assertTrue(results)
        self.assertIn("lol", [item["id"] for item in results])

        response = self.ajax("get", url + "?q=zzzzzz")
        self.assertEqual(response.json()["results"], [])

    # ------------------------------------------------------------------
    # Likes, pins, deletes
    # ------------------------------------------------------------------
    def test_like_toggle_json_and_fallback_redirect(self):
        url = reverse("community:message_toggle_like", args=[self.course.slug, self.second.pk])
        response = self.ajax("post", url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "liked": True, "count": 1})
        self.assertIn(self.student, self.second.likes.all())

        response = self.ajax("post", url)
        self.assertEqual(response.json(), {"ok": True, "liked": False, "count": 0})
        self.assertNotIn(self.student, self.second.likes.all())

        response = self.client.post(url)
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.endswith(f"#message-{self.second.pk}"))

    def test_pin_only_creator_can_pin(self):
        url = reverse("community:message_toggle_pin", args=[self.course.slug, self.second.pk])
        response = self.ajax("post", url)
        self.assertEqual(response.status_code, 403)
        self.second.refresh_from_db()
        self.assertFalse(self.second.is_pinned)

        self.client.force_login(self.creator)
        response = self.ajax("post", url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "pinned": True})
        self.second.refresh_from_db()
        self.assertTrue(self.second.is_pinned)

        response = self.ajax("post", url)
        self.assertEqual(response.json(), {"ok": True, "pinned": False})
        self.second.refresh_from_db()
        self.assertFalse(self.second.is_pinned)

    def test_delete_permissions_and_attachment_cleanup(self):
        url = reverse("community:message_send", args=[self.course.slug])
        upload = SimpleUploadedFile("remove-me.png", make_png(), content_type="image/png")
        response = self.ajax("post", url, {"attachment": upload})
        message = Message.objects.get(pk=response.json()["message"]["id"])
        file_path = message.attachment.path
        self.assertTrue(os.path.exists(file_path))

        # Another student can't delete it.
        self.client.force_login(self.other_student)
        delete_url = reverse("community:message_delete", args=[self.course.slug, message.pk])
        response = self.ajax("post", delete_url)
        self.assertEqual(response.status_code, 403)
        self.assertTrue(Message.objects.filter(pk=message.pk).exists())

        # The author can, and the uploaded file is removed from storage.
        self.client.force_login(self.student)
        response = self.ajax("post", delete_url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"ok": True, "id": message.pk})
        self.assertFalse(Message.objects.filter(pk=message.pk).exists())
        self.assertFalse(os.path.exists(file_path))

    def test_creator_can_moderate_other_members_messages(self):
        msg = Message.objects.create(community=self.community, author=self.other_student, body="Spam")
        self.client.force_login(self.creator)
        response = self.ajax(
            "post", reverse("community:message_delete", args=[self.course.slug, msg.pk])
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(Message.objects.filter(pk=msg.pk).exists())

    def test_review_mirror_cannot_be_deleted_from_chat(self):
        review = Review.objects.create(course=self.course, user=self.student, rating=5, body="Great")
        mirror = Message.objects.create(
            community=self.community, author=self.student, title="5-star review",
            body="Rated this course 5 out of 5.", review=review,
        )
        self.client.force_login(self.creator)
        response = self.ajax(
            "post", reverse("community:message_delete", args=[self.course.slug, mirror.pk])
        )
        self.assertEqual(response.status_code, 403)
        self.assertIn("course page", response.json()["error"])
        self.assertTrue(Message.objects.filter(pk=mirror.pk).exists())

    # ------------------------------------------------------------------
    # Polling
    # ------------------------------------------------------------------
    def test_poll_returns_only_newer_messages_from_this_community(self):
        url = reverse("community:message_poll", args=[self.course.slug])
        response = self.ajax("get", url + f"?after={self.first.pk}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["ok"])
        ids = [item["id"] for item in data["messages"]]
        self.assertEqual(ids, [self.second.pk, self.third.pk])
        self.assertEqual(data["last_id"], self.third.pk)
        html = data["messages"][0]["html"]
        self.assertIn("Welcome to the chat", html)
        self.assertIn("day_label", data["messages"][0])
        self.assertEqual(data["messages"][0]["day"], timezone.localtime(self.second.created).strftime("%Y-%m-%d"))
        self.assertNotIn("Other course secret", html)

        response = self.ajax("get", url + f"?after={self.third.pk}")
        data = response.json()
        self.assertEqual(data["messages"], [])
        self.assertEqual(data["last_id"], self.third.pk)

    # ------------------------------------------------------------------
    # Legacy URLs & review mirror integration
    # ------------------------------------------------------------------
    def test_legacy_post_detail_redirects_to_chat_anchor(self):
        response = self.client.get(
            reverse("community:post_detail", args=[self.course.slug, self.first.pk])
        )
        self.assertEqual(response.status_code, 302)
        self.assertTrue(response.url.endswith(f"#message-{self.first.pk}"))

    def test_legacy_comment_create_adds_reply_message(self):
        response = self.client.post(
            reverse("community:comment_create", args=[self.course.slug, self.first.pk]),
            {"body": "Legacy reply"},
        )
        reply = Message.objects.get(body="Legacy reply")
        self.assertEqual(reply.reply_to_id, self.first.pk)
        self.assertTrue(response.url.endswith(f"#message-{reply.pk}"))

    def test_legacy_post_create_adds_chat_message(self):
        response = self.client.post(
            reverse("community:post_create", args=[self.course.slug]),
            {"title": "Legacy title", "body": "Legacy body"},
        )
        message = Message.objects.get(body="Legacy body")
        self.assertEqual(message.title, "Legacy title")
        self.assertTrue(response.url.endswith(f"#message-{message.pk}"))

    def test_review_submission_mirrors_into_chat_and_updates_in_place(self):
        url = reverse("courses:review_submit", args=[self.course.slug])
        response = self.client.post(url, {"rating": 5, "body": "Loved it"})
        self.assertEqual(response.status_code, 302)
        review = Review.objects.get(course=self.course, user=self.student)
        mirror = Message.objects.get(review=review)
        self.assertEqual(mirror.community, self.community)
        self.assertEqual(mirror.author, self.student)
        self.assertEqual(mirror.title, "5-star review")
        self.assertIn("Rated this course 5 out of 5.", mirror.body)
        self.assertIn("Loved it", mirror.body)

        self.client.post(url, {"rating": 4, "body": "Updated thoughts"})
        self.assertEqual(Message.objects.filter(review=review).count(), 1)
        mirror = Message.objects.get(review=review)
        self.assertEqual(mirror.title, "4-star review")
        self.assertIn("Updated thoughts", mirror.body)

        review.delete()
        self.assertFalse(Message.objects.filter(pk=mirror.pk).exists())


class CommunityNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="notify-creator@test.gh", password="pw", full_name="Naa Creator",
            role=User.Role.CREATOR,
        )
        cls.student = User.objects.create_user(
            email="notify-student@test.gh", password="pw", full_name="Kofi Student",
        )
        cls.other_student = User.objects.create_user(
            email="notify-other@test.gh", password="pw", full_name="Ama Classmate",
        )
        cls.inactive_student = User.objects.create_user(
            email="notify-inactive@test.gh", password="pw", full_name="Inactive Learner",
        )
        cls.outsider = User.objects.create_user(
            email="notify-outsider@test.gh", password="pw", full_name="Nii Outsider",
        )
        cls.course = Course.objects.create(
            creator=cls.creator,
            title="Notify Course",
            summary="Notifications course",
            status=Course.Status.PUBLISHED,
        )
        cls.community = Community.objects.get(course=cls.course)
        cls.community.name = "Notify Course — Community"
        cls.community.description = "Group alerts"
        cls.community.save()
        Enrollment.objects.create(user=cls.student, course=cls.course, is_active=True)
        Enrollment.objects.create(user=cls.other_student, course=cls.course, is_active=True)
        Enrollment.objects.create(user=cls.inactive_student, course=cls.course, is_active=False)

        cls.other_course = Course.objects.create(
            creator=cls.creator,
            title="Second Course",
            summary="Another course",
            status=Course.Status.PUBLISHED,
        )
        cls.other_community = Community.objects.get(course=cls.other_course)
        cls.other_community.name = "Second Course — Community"
        cls.other_community.save()
        Enrollment.objects.create(user=cls.student, course=cls.other_course, is_active=True)

    def _make_message(self, sender, body, community=None):
        message = Message.objects.create(
            community=community or self.community, author=sender, body=body
        )
        notify_community_message(message)
        return message

    def test_new_message_notifies_members_and_creator_not_sender(self):
        self.client.force_login(self.student)
        response = self.client.post(
            reverse("community:message_send", args=[self.course.slug]),
            {"body": "Fresh group update"},
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        message = Message.objects.get(body="Fresh group update")
        recipients = set(
            Notification.objects.filter(message=message).values_list("recipient_id", flat=True)
        )
        self.assertEqual(recipients, {self.creator.pk, self.other_student.pk})
        notification = Notification.objects.get(message=message, recipient=self.creator)
        self.assertEqual(notification.actor, self.student)
        self.assertEqual(notification.community, self.community)
        self.assertEqual(notification.kind, Notification.Kind.COMMUNITY_MESSAGE)
        self.assertIn("Fresh group update", notification.excerpt)
        self.assertFalse(notification.is_read)
        self.assertIsNone(notification.read_at)
        self.assertFalse(
            Notification.objects.filter(message=message, recipient=self.student).exists()
        )
        self.assertFalse(
            Notification.objects.filter(message=message, recipient=self.inactive_student).exists()
        )

    def test_creator_message_notifies_active_students(self):
        message = self._make_message(self.creator, "Class starts at 6pm")
        recipients = set(
            Notification.objects.filter(message=message).values_list("recipient_id", flat=True)
        )
        self.assertEqual(recipients, {self.student.pk, self.other_student.pk})

    def test_review_mirror_and_explicit_review_message_do_not_notify(self):
        review = Review.objects.create(
            course=self.course, user=self.student, rating=5, body="Great course"
        )
        mirror = Message.objects.create(
            community=self.community,
            author=self.student,
            title="5-star review",
            body="Rated this course 5 out of 5. Great course",
            review=review,
        )
        self.assertEqual(notify_community_message(mirror), 0)
        self.assertFalse(Notification.objects.filter(message=mirror).exists())

    def test_legacy_post_and_comment_endpoints_notify_members(self):
        self.client.force_login(self.student)
        self.client.post(
            reverse("community:post_create", args=[self.course.slug]),
            {"title": "Legacy thread", "body": "Posted through old form"},
        )
        post = Message.objects.get(title="Legacy thread")
        self.assertTrue(Notification.objects.filter(message=post, recipient=self.creator).exists())
        self.client.post(
            reverse("community:comment_create", args=[self.course.slug, post.pk]),
            {"body": "Legacy reply"},
        )
        reply = Message.objects.get(body="Legacy reply")
        self.assertTrue(Notification.objects.filter(message=reply, recipient=self.other_student).exists())
        self.assertFalse(Notification.objects.filter(message=reply, recipient=self.student).exists())

    def test_notification_list_feed_and_read_controls(self):
        message = self._make_message(self.other_student, "Pinned homework reminder")
        self.client.force_login(self.student)
        notification = Notification.objects.get(recipient=self.student, message=message)

        page = self.client.get(reverse("community:notifications"))
        self.assertEqual(page.status_code, 200)
        self.assertContains(page, "Pinned homework reminder")
        self.assertContains(page, "Ama Classmate")
        self.assertContains(page, "Notify Course — Community")

        feed = self.client.get(
            reverse("community:notification_feed"), HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(feed.status_code, 200)
        payload = feed.json()
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["unread_count"], 1)
        self.assertEqual(payload["latest_id"], notification.pk)
        self.assertEqual(payload["notifications"][0]["actor"], "Ama Classmate")
        self.assertEqual(payload["notifications"][0]["community"], "Notify Course — Community")
        self.assertEqual(payload["notifications"][0]["community_slug"], self.course.slug)
        self.assertTrue(payload["notifications"][0]["unread"])

    def test_read_endpoint_only_touches_own_notifications(self):
        first = Notification.objects.create(
            recipient=self.student, actor=self.creator, community=self.community,
            excerpt="First unread",
        )
        second = Notification.objects.create(
            recipient=self.student, actor=self.creator, community=self.other_community,
            excerpt="Second unread",
        )
        foreign = Notification.objects.create(
            recipient=self.other_student, actor=self.creator, community=self.community,
            excerpt="Not for you",
        )
        self.client.force_login(self.student)
        response = self.client.post(reverse("community:notification_read", args=[first.pk]))
        self.assertRedirects(response, reverse("community:notifications"))
        first.refresh_from_db()
        self.assertTrue(first.is_read)
        self.assertIsNotNone(first.read_at)

        response = self.client.post(reverse("community:notification_read", args=[foreign.pk]))
        self.assertEqual(response.status_code, 404)
        foreign.refresh_from_db()
        self.assertFalse(foreign.is_read)

        response = self.client.post(
            reverse("community:notifications_read_all"), HTTP_X_REQUESTED_WITH="XMLHttpRequest"
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["unread_count"], 0)
        second.refresh_from_db()
        self.assertTrue(second.is_read)
        foreign.refresh_from_db()
        self.assertFalse(foreign.is_read)

    def test_opening_community_marks_only_that_group_read(self):
        group_one = Notification.objects.create(
            recipient=self.student, actor=self.other_student, community=self.community,
            excerpt="Hello here",
        )
        group_two = Notification.objects.create(
            recipient=self.student, actor=self.creator, community=self.other_community,
            excerpt="Other group chatter",
        )
        self.client.force_login(self.student)
        response = self.client.get(reverse("community:community", args=[self.course.slug]))
        self.assertEqual(response.status_code, 200)
        group_one.refresh_from_db()
        group_two.refresh_from_db()
        self.assertTrue(group_one.is_read)
        self.assertFalse(group_two.is_read)

    def test_message_poll_marks_community_notifications_read(self):
        message = self._make_message(self.other_student, "Poll should clear this")
        notification = Notification.objects.get(recipient=self.student, message=message)
        self.client.force_login(self.student)
        response = self.client.get(
            reverse("community:message_poll", args=[self.course.slug]),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        notification.refresh_from_db()
        self.assertTrue(notification.is_read)

    def test_pages_require_login_and_show_notification_ui(self):
        for name in ("notifications", "notification_feed"):
            response = self.client.get(reverse(f"community:{name}"))
            self.assertEqual(response.status_code, 302, name)
        self.client.force_login(self.student)
        page = self.client.get(reverse("accounts:my_learning"))
        self.assertContains(page, 'id="notification-menu"')
        self.assertContains(page, 'id="notification-bell"')
        self.assertContains(page, "notifications.js")
        self.assertContains(page, reverse("community:groups"))
        self.assertContains(page, reverse("community:notifications"))


class CommunityGroupsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="groups-creator@test.gh", password="pw", full_name="Group Creator",
            role=User.Role.CREATOR,
        )
        cls.other_creator = User.objects.create_user(
            email="groups-other-creator@test.gh", password="pw", full_name="Other Creator",
            role=User.Role.CREATOR,
        )
        cls.student = User.objects.create_user(
            email="groups-student@test.gh", password="pw", full_name="Group Student",
        )
        cls.outsider = User.objects.create_user(
            email="groups-outsider@test.gh", password="pw", full_name="Outsider",
        )
        cls.course_one = Course.objects.create(
            creator=cls.creator, title="Creator Owned Group", summary="Owned",
            status=Course.Status.PUBLISHED,
        )
        cls.group_one = Community.objects.get(course=cls.course_one)
        cls.group_one.name = "Creator Owned Group — Community"
        cls.group_one.description = "Creator group chat"
        cls.group_one.save()
        cls.course_two = Course.objects.create(
            creator=cls.other_creator, title="Enrolled Group Two", summary="Enrolled",
            status=Course.Status.PUBLISHED,
        )
        cls.group_two = Community.objects.get(course=cls.course_two)
        cls.group_two.name = "Enrolled Group Two — Community"
        cls.group_two.description = "Enrolled chat"
        cls.group_two.save()
        cls.course_three = Course.objects.create(
            creator=cls.other_creator, title="Inactive Group Three", summary="Inactive",
            status=Course.Status.PUBLISHED,
        )
        cls.group_three = Community.objects.get(course=cls.course_three)
        cls.group_three.name = "Inactive Group Three — Community"
        cls.group_three.save()
        Enrollment.objects.create(user=cls.student, course=cls.course_two, is_active=True)
        Enrollment.objects.create(user=cls.student, course=cls.course_three, is_active=False)
        cls.latest = Message.objects.create(
            community=cls.group_two, author=cls.other_creator, body="Welcome to group two"
        )

    def test_groups_require_login(self):
        response = self.client.get(reverse("community:groups"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_student_sees_active_enrolled_groups_only_with_activity(self):
        self.client.force_login(self.student)
        response = self.client.get(reverse("community:groups"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Enrolled Group Two")
        self.assertContains(response, "Welcome to group two")
        self.assertContains(response, "1 message")
        self.assertNotContains(response, "Creator Owned Group")
        self.assertNotContains(response, "Inactive Group Three")
        self.assertContains(response, reverse("community:community", args=[self.course_two.slug]))

    def test_creator_sees_owned_groups_only(self):
        self.client.force_login(self.creator)
        response = self.client.get(reverse("community:groups"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Creator Owned Group")
        self.assertNotContains(response, "Enrolled Group Two")
        self.assertNotContains(response, "Inactive Group Three")

    def test_unread_notifications_are_counted_per_group(self):
        Notification.objects.create(
            recipient=self.student, actor=self.other_creator, community=self.group_two,
            message=self.latest, excerpt="Welcome to group two",
        )
        self.client.force_login(self.student)
        response = self.client.get(reverse("community:groups"))
        self.assertContains(response, "1 unread")
        self.assertContains(response, "1 new")

    def test_outsider_sees_empty_state(self):
        self.client.force_login(self.outsider)
        response = self.client.get(reverse("community:groups"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "No community groups yet")
        self.assertNotContains(response, "Enrolled Group Two")

    def test_navigation_links_exist_for_creator_studio_and_learner_dropdown(self):
        self.client.force_login(self.creator)
        studio = self.client.get(reverse("courses:dashboard"))
        self.assertContains(studio, reverse("community:groups"))
        self.assertContains(studio, reverse("community:notifications"))
        self.assertContains(studio, 'id="notification-menu"')

        self.client.force_login(self.student)
        learning = self.client.get(reverse("accounts:my_learning"))
        self.assertContains(learning, reverse("community:groups"))
        self.assertContains(learning, "Community groups")
        self.assertContains(learning, reverse("community:notifications"))
        self.assertContains(learning, 'id="notification-menu"')


class GifSearchTests(SimpleTestCase):
    def setUp(self):
        super().setUp()
        cache.clear()

    def test_without_api_key_uses_local_pack(self):
        with patch("community.gifs.requests.get") as get:
            results, provider = search_gifs("laugh")
        get.assert_not_called()
        self.assertEqual(provider, "local")
        self.assertIn("lol", [item["id"] for item in results])

    @override_settings(GIPHY_API_KEY="test-key")
    def test_giphy_search_maps_only_allowed_results(self):
        payload = {
            "data": [
                {
                    "id": "abc",
                    "title": "Clap",
                    "images": {
                        "fixed_height": {"url": "https://media.giphy.com/media/abc/giphy.gif"},
                        "fixed_height_small": {"url": "https://media.giphy.com/media/abc/200.gif"},
                    },
                },
                {
                    "id": "bad",
                    "title": "Bad",
                    "images": {"fixed_height": {"url": "https://evil.example/x.gif"}},
                },
            ]
        }
        response = MagicMock()
        response.json.return_value = payload
        response.raise_for_status.return_value = None
        with patch("community.gifs.requests.get", return_value=response) as get:
            results, provider = search_gifs("clap")
        self.assertEqual(provider, "giphy")
        self.assertEqual(
            results,
            [
                {
                    "id": "abc",
                    "title": "Clap",
                    "url": "https://media.giphy.com/media/abc/giphy.gif",
                    "preview": "https://media.giphy.com/media/abc/200.gif",
                }
            ],
        )
        args, kwargs = get.call_args
        self.assertTrue(args[0].endswith("/search"))
        self.assertEqual(kwargs["params"]["q"], "clap")
        self.assertEqual(kwargs["params"]["api_key"], "test-key")
        # A second identical search is served from cache.
        with patch("community.gifs.requests.get") as second_get:
            cached_results, cached_provider = search_gifs("clap")
        second_get.assert_not_called()
        self.assertEqual(cached_provider, "giphy")
        self.assertEqual(cached_results, results)

    @override_settings(GIPHY_API_KEY="test-key")
    def test_giphy_failure_falls_back_to_local_pack(self):
        with self.assertLogs("community.gifs", level="WARNING"):
            with patch(
                "community.gifs.requests.get",
                side_effect=requests.ConnectionError("giphy unreachable"),
            ):
                results, provider = search_gifs("congrats")
        self.assertEqual(provider, "local")
        self.assertIn("congrats", [item["id"] for item in results])


class CommunityTemplateFilterTests(SimpleTestCase):
    def test_chat_text_escapes_html_and_linkifies(self):
        result = chat_text('<b>Hi</b> https://example.com/a?b=1&c=2.\nNext www.learnsasa.com')
        self.assertIn("&lt;b&gt;Hi&lt;/b&gt;", result)
        self.assertNotIn("<b>Hi</b>", result)
        self.assertIn('href="https://example.com/a?b=1&amp;c=2"', result)
        self.assertIn('href="https://www.learnsasa.com"', result)
        self.assertIn("<br>Next ", result)
        self.assertNotIn('">.', result)

    def test_chat_text_handles_javascript_and_quotes(self):
        result = chat_text('javascript:alert("x") https://example.com')
        self.assertNotIn('href="javascript', result)
        self.assertIn("javascript:alert(&quot;x&quot;)", result)

    def test_chat_day_labels(self):
        now = timezone.now()
        self.assertEqual(chat_day_label(now), "Today")
        self.assertEqual(chat_day_label(now - timedelta(days=1)), "Yesterday")
        older = timezone.localtime(now - timedelta(days=400))
        label = chat_day_label(now - timedelta(days=400))
        self.assertNotIn(label, ("Today", "Yesterday"))
        self.assertIn(str(older.year), label)

        same_year = timezone.localtime(now - timedelta(days=40))
        self_year_label = chat_day_label(now - timedelta(days=40))
        self.assertIn(same_year.strftime("%d %b"), self_year_label)
        self.assertEqual(chat_day(now), "Today")
        self.assertEqual(chat_day(""), "")
