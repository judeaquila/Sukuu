from datetime import timedelta

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, TestCase
from django.urls import reverse
from django.utils import timezone
from django.utils.safestring import SafeString

from .forms import CourseForm, LessonForm
from .models import Course, Enrollment, Lesson, Module, Review
from .richtext import clean_rich_text, looks_like_html, plain_text_to_html
from .templatetags.extras import rich_text

User = get_user_model()


class RichTextSanitizerTests(SimpleTestCase):
    def test_keeps_supported_formatting(self):
        html = (
            "<h2>Heading</h2><p><strong>Bold</strong> <em>italic</em> "
            "<u>under</u> <s>struck</s></p>"
            "<ul><li>One</li><li>Two</li></ul>"
            "<ol><li>First</li></ol>"
            "<blockquote><p>Quote</p></blockquote>"
            "<pre><code>x = 1</code></pre><hr>"
        )
        self.assertEqual(clean_rich_text(html), html)

    def test_drops_script_style_and_iframe_contents(self):
        dirty = (
            "<p>Before</p><script>alert('xss')</script>"
            "<style>body{background:red}</style>"
            '<iframe src="https://evil.example"></iframe>'
            "<p>After</p>"
        )
        cleaned = clean_rich_text(dirty)
        self.assertEqual(cleaned, "<p>Before</p><p>After</p>")
        self.assertNotIn("alert", cleaned)
        self.assertNotIn("background:red", cleaned)

    def test_strips_event_handlers_and_unsafe_urls(self):
        dirty = (
            '<p><a href="javascript:alert(1)" onclick="steal()">bad</a> '
            '<a href="https://learnsasa.com" target="_blank">good</a></p>'
        )
        cleaned = clean_rich_text(dirty)
        self.assertNotIn("javascript:", cleaned)
        self.assertNotIn("onclick", cleaned)
        self.assertIn('href="https://learnsasa.com"', cleaned)
        self.assertIn('rel="noopener noreferrer nofollow"', cleaned)
        self.assertIn(">bad</a>", cleaned)  # readable text is kept

    def test_strips_images_and_unknown_tags(self):
        cleaned = clean_rich_text('<p>Hi <img src="x" onerror="alert(1)"> there</p><div>extra</div>')
        self.assertEqual(cleaned, "<p>Hi  there</p>extra")

    def test_blank_or_whitespace_html_becomes_empty(self):
        for value in ("", "   ", "<p>&nbsp;</p>", "<p>  <br> </p>"):
            self.assertEqual(clean_rich_text(value), "")

    def test_plain_text_becomes_paragraphs_and_lists(self):
        raw = (
            "Intro line\r\n"
            "\r\n"
            "- Free setup\r\n"
            "- Catalogues & broadcast lists\r\n"
            "continued detail\r\n"
            "\r\n"
            "1. Step one\r\n"
            "2. Step two\r\n"
            "\r\n"
            "Closing line"
        )
        self.assertEqual(
            clean_rich_text(raw),
            "<p>Intro line</p>\n"
            "<ul><li>Free setup</li><li>Catalogues &amp; broadcast lists continued detail</li></ul>\n"
            "<ol><li>Step one</li><li>Step two</li></ol>\n"
            "<p>Closing line</p>",
        )

    def test_plain_text_is_escaped(self):
        self.assertFalse(looks_like_html("plain & simple < 5 > 3"))
        self.assertEqual(clean_rich_text("plain & simple < 5 > 3"), "<p>plain &amp; simple &lt; 5 &gt; 3</p>")
        self.assertEqual(plain_text_to_html("A\nB"), "<p>A<br>B</p>")

    def test_cleaning_is_idempotent(self):
        once = clean_rich_text('<p>Hi <a href="https://example.com" target="_blank">link</a></p>')
        self.assertEqual(clean_rich_text(once), once)


class RichTextTemplateFilterTests(SimpleTestCase):
    def test_filter_sanitizes_and_marks_safe(self):
        rendered = rich_text('<p>Hello <strong>world</strong></p><script>alert(1)</script>')
        self.assertIsInstance(rendered, SafeString)
        self.assertEqual(rendered, "<p>Hello <strong>world</strong></p>")

    def test_filter_converts_legacy_plain_text(self):
        rendered = rich_text("Intro\n\n- One\n- Two")
        self.assertEqual(
            rendered,
            "<p>Intro</p>\n<ul><li>One</li><li>Two</li></ul>",
        )


class RichTextFormTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="creator@richtext.gh", password="pw", full_name="Rich Creator",
            role=User.Role.CREATOR,
        )
        cls.course = Course.objects.create(
            creator=cls.creator, title="Rich Course", summary="Summary",
            description="Legacy plain intro\n\n- First point\n- Second point",
            status=Course.Status.PUBLISHED,
        )
        cls.module = Module.objects.create(course=cls.course, title="Module One")
        cls.lesson = Lesson.objects.create(
            module=cls.module, title="Rich Lesson",
            content="Legacy note\n\n1. Step one\n2. Step two",
        )

    def _course_post(self, **overrides):
        data = {
            "title": "Rich Course",
            "summary": "Summary",
            "description": "<p>Safe <strong>description</strong></p>",
            "category": Course.Category.OTHER,
            "level": Course.Level.BEGINNER,
            "price": "0",
            "original_price": "",
            "status": Course.Status.DRAFT,
        }
        data.update(overrides)
        return data

    def _lesson_post(self, **overrides):
        data = {
            "module": self.module.pk,
            "title": "New Lesson",
            "video_url": "",
            "duration_minutes": "",
            "content": "<p>Safe <strong>notes</strong></p>",
            "is_free_preview": "",
            "order": "",
        }
        data.update(overrides)
        return data

    def test_course_form_marks_widgets_for_rich_editor(self):
        form = CourseForm()
        attrs = form.fields["description"].widget.attrs
        self.assertEqual(attrs.get("data-rich-editor"), "true")
        self.assertIn("Describe what students will learn", attrs.get("placeholder", ""))

    def test_lesson_form_marks_widgets_for_rich_editor(self):
        form = LessonForm()
        attrs = form.fields["content"].widget.attrs
        self.assertEqual(attrs.get("data-rich-editor"), "true")
        self.assertIn("Write key points", attrs.get("placeholder", ""))

    def test_course_form_sanitizes_description_and_saves_html(self):
        form = CourseForm(
            self._course_post(
                description='<p>Hello <em>there</em></p><script>alert(1)</script>'
                '<p><a href="javascript:alert(2)" onclick="x()">bad</a></p>'
            )
        )
        self.assertTrue(form.is_valid(), form.errors)
        course = form.save(commit=False)
        course.creator = self.creator
        course.save()
        self.assertEqual(
            course.description,
            "<p>Hello <em>there</em></p>"
            '<p><a rel="noopener noreferrer nofollow">bad</a></p>',
        )

    def test_course_form_converts_legacy_plain_text_initial_for_editing(self):
        form = CourseForm(instance=self.course)
        self.assertEqual(
            form.initial["description"],
            "<p>Legacy plain intro</p>\n<ul><li>First point</li><li>Second point</li></ul>",
        )
        self.assertEqual(form["description"].value(), form.initial["description"])

    def test_lesson_form_sanitizes_content_and_saves_html(self):
        form = LessonForm(self._lesson_post(
            content='<h3>Notes</h3><ul><li>One</li></ul><iframe src="https://evil"></iframe>'
        ), course=self.course)
        self.assertTrue(form.is_valid(), form.errors)
        lesson = form.save()
        self.assertEqual(lesson.content, "<h3>Notes</h3><ul><li>One</li></ul>")

    def test_lesson_form_converts_legacy_plain_text_initial_for_editing(self):
        form = LessonForm(instance=self.lesson, course=self.course)
        self.assertEqual(
            form.initial["content"],
            "<p>Legacy note</p>\n<ol><li>Step one</li><li>Step two</li></ol>",
        )
        self.assertEqual(form["content"].value(), form.initial["content"])

    def test_create_and_edit_views_render_rich_editor(self):
        self.client.force_login(self.creator)
        for url in (
            reverse("courses:course_create"),
            reverse("courses:course_update", args=[self.course.slug]),
            reverse("courses:lesson_create", args=[self.course.slug]),
            reverse("courses:lesson_update", args=[self.course.slug, self.lesson.pk]),
        ):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertContains(response, "ckeditor.js")
            self.assertContains(response, 'data-rich-editor="true"')

    def test_course_update_view_stores_sanitized_html(self):
        self.client.force_login(self.creator)
        response = self.client.post(
            reverse("courses:course_update", args=[self.course.slug]),
            self._course_post(
                description='<h2>Updated</h2><p>Body</p><script>alert(1)</script>'
            ),
        )
        self.assertEqual(response.status_code, 302)
        self.course.refresh_from_db()
        self.assertEqual(self.course.description, "<h2>Updated</h2><p>Body</p>")

    def test_lesson_update_ajax_stores_sanitized_html(self):
        self.client.force_login(self.creator)
        response = self.client.post(
            reverse("courses:lesson_update", args=[self.course.slug, self.lesson.pk]),
            self._lesson_post(content='<p>New notes</p><script>alert(1)</script>'),
            HTTP_X_REQUESTED_WITH="XMLHttpRequest",
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["ok"])
        self.lesson.refresh_from_db()
        self.assertEqual(self.lesson.content, "<p>New notes</p>")


class RichTextRenderTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="creator@render.gh", password="pw", full_name="Render Creator",
            role=User.Role.CREATOR,
        )
        cls.course = Course.objects.create(
            creator=cls.creator, title="Rendered Course", summary="Summary",
            status=Course.Status.PUBLISHED,
        )
        cls.module = Module.objects.create(course=cls.course, title="Module One")
        cls.lesson = Lesson.objects.create(module=cls.module, title="Rendered Lesson")

    def setUp(self):
        self.client.force_login(self.creator)

    def test_course_detail_renders_rich_text_and_sanitizes_on_output(self):
        # Bypass the form to prove the template filter sanitizes stored HTML too.
        Course.objects.filter(pk=self.course.pk).update(
            description='<h2>About</h2><p>Learn <strong>real</strong> skills.</p>'
            '<script>window.pwned = true</script>'
        )
        response = self.client.get(reverse("courses:course_detail", args=[self.course.slug]))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="rich-text mt-3 text-gray-700"')
        self.assertContains(response, "<h2>About</h2>")
        self.assertContains(response, "<p>Learn <strong>real</strong> skills.</p>", html=True)
        self.assertNotContains(response, "window.pwned")

    def test_lesson_detail_renders_rich_text_and_sanitizes_on_output(self):
        Lesson.objects.filter(pk=self.lesson.pk).update(
            content='<p>Watch <em>carefully</em>.</p><ul><li>Note one</li></ul>'
            '<img src="x" onerror="alert(1)">'
        )
        response = self.client.get(
            reverse("courses:lesson_detail", args=[self.course.slug, self.lesson.slug])
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'class="rich-text mt-5 border-t border-gray-100 pt-5 text-gray-700"')
        self.assertContains(response, "<p>Watch <em>carefully</em>.</p>", html=True)
        self.assertContains(response, "<ul><li>Note one</li></ul>", html=True)
        self.assertNotContains(response, "onerror")


class CreatorStudioCoursesTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.creator = User.objects.create_user(
            email="studio@creator.gh", password="pw", full_name="Studio Creator",
            role=User.Role.CREATOR,
        )
        cls.other = User.objects.create_user(
            email="other@creator.gh", password="pw", full_name="Other Creator",
            role=User.Role.CREATOR,
        )
        cls.student = User.objects.create_user(
            email="learner@studio.gh", password="pw", full_name="Studio Learner",
        )

        now = timezone.now()
        cls.courses = []
        for i in range(5):
            course = Course.objects.create(
                creator=cls.creator,
                title=f"Studio Course {i + 1}",
                summary=f"Summary {i + 1}",
                price=f"{i * 10}.00",
                status=Course.Status.PUBLISHED if i % 2 == 0 else Course.Status.DRAFT,
            )
            # Make Studio Course 1 the newest, then 2, 3, 4, 5.
            Course.objects.filter(pk=course.pk).update(created=now - timedelta(days=i))
            cls.courses.append(course)

        Course.objects.filter(pk=cls.courses[0].pk).update(
            cover_image="covers/studio-thumb.jpg"
        )
        cls.other_course = Course.objects.create(
            creator=cls.other, title="Other Creator Course", summary="Not yours",
            status=Course.Status.PUBLISHED,
        )

        module = Module.objects.create(course=cls.courses[0], title="Module One")
        Lesson.objects.create(module=module, title="Lesson One")
        Lesson.objects.create(module=module, title="Lesson Two")
        Enrollment.objects.create(user=cls.student, course=cls.courses[0], is_active=True)
        Review.objects.create(course=cls.courses[0], user=cls.student, rating=5)

    def setUp(self):
        self.client.force_login(self.creator)

    def test_creator_courses_page_requires_login(self):
        self.client.logout()
        response = self.client.get(reverse("courses:creator_courses"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/accounts/login/", response.url)

    def test_creator_courses_page_lists_only_own_courses_in_grid(self):
        response = self.client.get(reverse("courses:creator_courses"))
        self.assertEqual(response.status_code, 200)
        for course in self.courses:
            self.assertContains(response, course.title)
        self.assertNotContains(response, self.other_course.title)
        self.assertContains(response, 'src="/media/covers/studio-thumb.jpg"')
        self.assertContains(response, "sm:grid-cols-2 xl:grid-cols-3")
        self.assertContains(response, "5 courses in your school")
        self.assertContains(response, reverse("courses:course_manage", args=[self.courses[0].slug]))
        self.assertContains(response, reverse("courses:course_update", args=[self.courses[0].slug]))
        self.assertContains(response, reverse("courses:course_delete", args=[self.courses[0].slug]))
        self.assertContains(response, "1 module")
        self.assertContains(response, "2 lessons")
        self.assertContains(response, "1 student")
        self.assertContains(response, "View public page")

    def test_creator_sidebar_links_to_courses_not_new_course(self):
        response = self.client.get(reverse("courses:dashboard"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, f'href="{reverse("courses:creator_courses")}"')
        self.assertContains(response, "<span>Courses</span>")
        self.assertNotContains(response, "<span>New Course</span>")

    def test_dashboard_shows_limited_courses_with_thumbnails_and_all_link(self):
        response = self.client.get(reverse("courses:dashboard"))
        self.assertEqual(response.status_code, 200)
        for course in self.courses[:3]:
            self.assertContains(response, course.title)
        for course in self.courses[3:]:
            self.assertNotContains(response, course.title)
        self.assertNotContains(response, self.other_course.title)
        self.assertContains(response, 'src="/media/covers/studio-thumb.jpg"')
        self.assertContains(response, f'href="{reverse("courses:creator_courses")}"')
        self.assertContains(response, "View all courses (5)")

    def test_course_create_and_manage_back_links_go_to_courses_page(self):
        create_response = self.client.get(reverse("courses:course_create"))
        self.assertEqual(create_response.status_code, 200)
        self.assertContains(create_response, f'href="{reverse("courses:creator_courses")}"')
        self.assertContains(create_response, "All Courses")

        manage_response = self.client.get(
            reverse("courses:course_manage", args=[self.courses[0].slug])
        )
        self.assertEqual(manage_response.status_code, 200)
        self.assertContains(manage_response, f'href="{reverse("courses:creator_courses")}"')
        self.assertContains(manage_response, "All Courses")
