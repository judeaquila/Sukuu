"""
Add five more demo courses to the catalogue: run
`.venv\\Scripts\\python manage.py seed_courses`.

Idempotent — courses are matched by slug, so re-running only fills in
courses that are missing. Three paid courses (with a compare-at price) and
two free courses, spread across Finance, Design, Agriculture, Languages and
Trades. Every course ships with modules, timed lessons and a free preview.
Cover images are intentionally left blank — see COURSE_COVER_PROMPTS.md.
"""

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User
from courses.models import Course, Lesson, Module

PLACEHOLDER_VIDEO = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"

LESSON_NOTES = (
    "In this lesson we walk through the topic step by step, with "
    "Ghana-specific examples you can copy today.\n\n"
    "1. Watch the lesson and note the key ideas.\n"
    "2. Download the checklist or worksheet in the resources.\n"
    "3. Post your assignment in the community for feedback."
)


COURSES = [
    {
        "slug": "smart-money-budgeting-saving-investing-ghana",
        "creator": "ama@creator.gh",
        "title": "Smart Money: Budgeting, Saving & Investing in Ghana",
        "summary": "Take control of your salary, build an emergency fund, and invest wisely in Ghana's markets.",
        "description": (
            "A practical money course for young professionals, freelancers and "
            "small business owners in Ghana.\n\n"
            "- Budgeting for irregular and monthly income\n"
            "- Building a 3-6 month emergency fund\n"
            "- T-Bills, mutual funds, fixed deposits & Ghana Stock Exchange basics\n"
            "- Avoiding MoMo debt traps and 'susu' pitfalls\n"
            "- A one-page monthly money plan you'll actually use"
        ),
        "category": Course.Category.FINANCE,
        "level": Course.Level.INTERMEDIATE,
        "price": "85.00",
        "original_price": "120.00",
        "modules": [
            ("Know your money", [
                ("Where your salary really goes", True, 360),
                ("The 50/30/20 budget, Ghana edition", False, 420),
                ("Tracking MoMo & cash spending", False, 330),
            ]),
            ("Save and invest with confidence", [
                ("Building your emergency fund first", False, 390),
                ("T-Bills, mutual funds & fixed deposits", False, 480),
                ("Investing on the Ghana Stock Exchange", False, 450),
                ("Avoiding scam 'investment' schemes", False, 300),
            ]),
            ("Your money plan", [
                ("Making your first budget in the template", False, 420),
                ("Paying off debt without shame", False, 360),
                ("Staying consistent month after month", False, 300),
            ]),
        ],
    },
    {
        "slug": "canva-design-ghanaian-small-businesses",
        "creator": "kojo@creator.gh",
        "title": "Canva Design for Ghanaian Small Businesses",
        "summary": "Design flyers, product posters and social media graphics that sell — no design experience needed.",
        "description": (
            "Learn to make professional-looking marketing designs for your "
            "business using Canva's free tools, even from your phone.\n\n"
            "- Setting up a brand kit with your colours, fonts and logo\n"
            "- Flyers, price lists, WhatsApp status graphics and event posters\n"
            "- Product mockups and photo backgrounds using your phone\n"
            "- Exporting the right sizes for Instagram, WhatsApp and print"
        ),
        "category": Course.Category.DESIGN,
        "level": Course.Level.BEGINNER,
        "price": "70.00",
        "original_price": "100.00",
        "modules": [
            ("Design like a pro (even on your phone)", [
                ("Why good design sells in Ghana", True, 300),
                ("Setting up your brand kit in Canva", False, 420),
                ("Fonts, colours & layout rules that work", False, 390),
            ]),
            ("Make your first designs", [
                ("A flyer for your next promo", False, 480),
                ("Price list & menu designs", False, 420),
                ("WhatsApp status & Instagram posts", False, 450),
                ("Printing right: sizes, bleed & local printers", False, 360),
            ]),
        ],
    },
    {
        "slug": "backyard-poultry-farming-50-to-500-birds",
        "creator": "ama@creator.gh",
        "title": "Backyard Poultry Farming: From 50 to 500 Birds",
        "summary": "Start a profitable poultry business at home — housing, feed, disease control and selling to real buyers.",
        "description": (
            "A step-by-step guide to raising healthy broilers and layers in "
            "your backyard, whether you're in Accra, Kumasi or a village.\n\n"
            "- Choosing the right birds and day-old chicks\n"
            "- Housing, brooding and space planning\n"
            "- Feed rations, vaccination schedules & biosecurity\n"
            "- Costing your birds and pricing for profit\n"
            "- Finding traders, hotels and families to buy"
        ),
        "category": Course.Category.AGRICULTURE,
        "level": Course.Level.BEGINNER,
        "price": "95.00",
        "original_price": "130.00",
        "modules": [
            ("Start right", [
                ("Is poultry farming profitable in Ghana?", True, 360),
                ("Buying healthy day-old chicks", False, 330),
                ("Housing & brooding on a budget", False, 450),
            ]),
            ("Raise healthy birds", [
                ("Feeding: starter, grower & finisher rations", False, 480),
                ("Vaccinations & common diseases", False, 420),
                ("Biosecurity and daily routines", False, 300),
            ]),
            ("Sell and grow", [
                ("Costing per bird & pricing for profit", False, 360),
                ("Finding buyers: traders, hotels & neighbours", False, 330),
                ("Scaling from 50 to 500 birds", False, 390),
            ]),
        ],
    },
    {
        "slug": "everyday-twi-for-beginners",
        "creator": "kojo@creator.gh",
        "title": "Everyday Twi for Beginners",
        "summary": "Greet, shop, bargain and make friends in Twi — practical speaking and listening for everyday life.",
        "description": (
            "A friendly beginner course in Asante Twi for everyday "
            "conversations, taught at a natural pace.\n\n"
            "- Greetings for morning, afternoon and evening\n"
            "- Introducing yourself and asking basic questions\n"
            "- Numbers, money and bargaining at the market\n"
            "- Ordering food, giving directions and polite phrases\n"
            "- Listening practice with slow, clear audio"
        ),
        "category": Course.Category.LANGUAGES,
        "level": Course.Level.BEGINNER,
        "price": "0.00",
        "original_price": None,
        "modules": [
            ("Greetings & introductions", [
                ("Pronunciation basics", True, 300),
                ("Good morning to good evening: greetings", False, 330),
                ("What's your name? Introducing yourself", False, 360),
            ]),
            ("Out and about", [
                ("Numbers & money", False, 390),
                ("At the market: asking prices & bargaining", False, 420),
                ("Ordering food & drinks", False, 330),
                ("Polite words & local phrases", False, 300),
            ]),
        ],
    },
    {
        "slug": "home-solar-backup-power-basics",
        "creator": "ama@creator.gh",
        "title": "Home Solar & Backup Power Basics",
        "summary": "Understand solar panels, batteries and inverters — plan a simple backup system for your home or shop.",
        "description": (
            "Cut through the jargon and learn how home solar and backup power "
            "systems work in Ghana, so you can buy and size the right setup.\n\n"
            "- How solar panels, charge controllers, batteries and inverters fit together\n"
            "- Estimating your daily energy needs in watts and watt-hours\n"
            "- Sizing a small system for lights, TV, fridge and phone charging\n"
            "- Choosing lithium vs lead-acid batteries & avoiding fake products\n"
            "- Safety basics: wiring, fuses and working with an installer"
        ),
        "category": Course.Category.TRADES,
        "level": Course.Level.BEGINNER,
        "price": "0.00",
        "original_price": None,
        "modules": [
            ("Solar power, demystified", [
                ("How solar & backup systems work", True, 360),
                ("Panels, inverters, controllers & batteries explained", False, 480),
                ("Sizing your daily energy needs", False, 420),
            ]),
            ("Planning your backup system", [
                ("Choosing batteries: lithium vs lead-acid", False, 390),
                ("Calculating how long your battery lasts", False, 360),
                ("Working safely with installers & wiring", False, 330),
                ("Common mistakes & how to avoid them", False, 300),
                ("Shopping checklist for Ghana", False, 360),
            ]),
        ],
    },
]


class Command(BaseCommand):
    help = "Seed five additional courses (3 paid, 2 free) across various categories."

    def handle(self, *args, **options):
        created_slugs = []
        skipped_slugs = []

        for data in COURSES:
            email = data["creator"]
            try:
                creator = User.objects.get(email=email)
            except User.DoesNotExist as exc:
                raise CommandError(
                    f"Creator {email} not found — run `manage.py seed_demo` first."
                ) from exc

            if Course.objects.filter(slug=data["slug"]).exists():
                skipped_slugs.append(data["slug"])
                continue

            modules = data.pop("modules")
            course = Course.objects.create(
                creator=creator,
                title=data["title"],
                slug=data["slug"],
                summary=data["summary"],
                description=data["description"],
                category=data["category"],
                level=data["level"],
                price=data["price"],
                original_price=data["original_price"],
                status=Course.Status.PUBLISHED,
            )

            for module_title, lessons in modules:
                module = Module.objects.create(course=course, title=module_title)
                for lesson_title, is_preview, seconds in lessons:
                    Lesson.objects.create(
                        module=module,
                        title=lesson_title,
                        is_free_preview=is_preview,
                        duration_seconds=seconds,
                        video_url=PLACEHOLDER_VIDEO,
                        content=LESSON_NOTES,
                    )

            created_slugs.append(course.slug)
            kind = "Free" if course.is_free else f"GH₵{course.price}"
            self.stdout.write(
                self.style.SUCCESS(f"  + {course.title}  ({kind}, {course.category})")
            )

        if created_slugs:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created {len(created_slugs)} course(s); "
                    f"skipped {len(skipped_slugs)} already present."
                )
            )
        else:
            self.stdout.write("All five courses already exist — nothing to do.")
