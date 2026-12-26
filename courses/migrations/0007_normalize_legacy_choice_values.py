"""Normalise legacy lowercase choice values on Course.

Migration 0006 changed the choice *values* for status/category/level from
lowercase (e.g. "published", "tech", "beginner") to capitalised labels
("Published", "Tech", "Beginner") but rows created before that migration
kept the old values. Those rows no longer match queries filtering on
Course.Status.PUBLISHED, so old courses disappeared from the marketplace.

This data migration rewrites the legacy values in place.
"""

from django.db import migrations

CATEGORY_MAP = {
    "business": "Business",
    "tech": "Tech",
    "design": "Design",
    "marketing": "Marketing",
    "agriculture": "Agriculture",
    "fashion": "Fashion",
    "arts": "Arts",
    "finance": "Finance",
    "health": "Health",
    "education": "Education",
    "trades": "Trades",
    "languages": "Languages",
    "cooking": "Cooking",
    "other": "Other",
}

STATUS_MAP = {"draft": "Draft", "published": "Published"}
LEVEL_MAP = {"beginner": "Beginner", "intermediate": "Intermediate", "advanced": "Advanced"}


def _normalise(model, field, mapping):
    for old, new in mapping.items():
        model.objects.filter(**{field: old}).update(**{field: new})


def forwards(apps, schema_editor):
    Course = apps.get_model("courses", "Course")
    _normalise(Course, "status", STATUS_MAP)
    _normalise(Course, "category", CATEGORY_MAP)
    _normalise(Course, "level", LEVEL_MAP)


class Migration(migrations.Migration):
    dependencies = [
        ("courses", "0006_alter_course_category_alter_course_cover_image_and_more"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
