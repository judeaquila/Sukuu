# Product Name: LearnSasa
**Tagline:** Publish, monetize, and teach courses built for Africa, with Mobile Money payouts and built-in student communities.
**Target Audience:** African creators, coaches, and educators launching paid courses or MasterClasses, and students seeking locally relevant skills.

## Problems Solved & Core Value
* **Built for the African Context:** Empowers African creators to share locally relevant knowledge with learners across the continent.
* **Frictionless Local Payments:** Accepts student payments and sends creator payouts via local Mobile Money and banks. No Stripe or PayPal roadblocks.
* **Instant Monetization:** Start earning from day one with zero subscriber minimums or watch-hour thresholds.
* **All-in-One Course Communities:** Replaces scattered WhatsApp and Telegram groups with a dedicated private community inside every course.
* **Record Once, Earn Repeatedly:** Eliminates the burnout of re-teaching live MasterClasses every cohort.

## Core User Flow (4 Scenes in Order)
1. **Scene 1 — Publish Once, Sell Immediately (Creator Studio):** Creators upload their recorded lessons and launch a paid course page in minutes. No subscriber thresholds and no re-teaching the same MasterClass every cohort. *(UI Path: `courses:dashboard` → `/courses/dashboard/` [templates/courses/dashboard.html]; course creation at `courses:course_create` → `/courses/create/` [templates/courses/course_form.html]; course management at `courses:course_manage` → `/courses/<slug>/manage/` [templates/courses/course_manage.html])*
2. **Scene 2 — Frictionless Local Checkout (Mobile Money & Bank Payments):** Students enroll effortlessly using local Mobile Money or bank transfers, while creators get paid directly without PayPal or Stripe barriers. *(UI Path: `payments:course_checkout` → `/payments/checkout/course/<slug>/` [templates/payments/pay_modal.html]; Paystack callback at `payments:callback` → `/payments/callback/`)`
3. **Scene 3 — Distraction-Free Learning (Course Player):** Learners access structured, high-impact lessons tailored to the African landscape anytime, anywhere. *(UI Path: `courses:course_detail` → `/courses/<slug>/` [templates/courses/course_detail.html]; lesson player at `courses:lesson_detail` → `/courses/<course_slug>/lesson/<lesson_slug>/` [templates/courses/lesson_detail.html]; "My Learning" at `accounts:my_learning` → `/accounts/my-learning/` [templates/accounts/my_learning.html])*
4. **Scene 4 — Built-In Private Community (Course Discussion Hub):** Every course comes with its own private community space so creators and students connect right next to the lessons, replacing messy WhatsApp and Telegram groups. *(UI Path: `community:community` → `/community/<course_slug>/` [templates/community/community.html]; post creation at `community:post_create` → `/community/<course_slug>/new/`)*

## Brand & Visual Identity
* **Primary & Accent Colors:**
  * Primary brand / royal blue: `#1366B2` (Tailwind `brand` / `navy`)
  * Dark brand: `#0D4E8C` (Tailwind `brand.dark` / `navy.dark`)
  * Light brand: `#2F8FDE` (Tailwind `brand.light` / `navy.light`)
  * Brand tint `50`: `#EAF3FB` (Tailwind `brand.50`)
  * Gold accent: `#FCD116` (Tailwind `gold`), dark gold `#E5B90A` (Tailwind `gold.dark`)
  * Ghana red accent: `#CE1126` (Tailwind `ghred`)
  * Theme-color / favicon fill: `#1366B2`
* **Typography:**
  * Display font (page headings `h1`, `h2`): "Baloo 2" (Google Fonts weights 600, 700, 800; Tailwind `font-display`)
  * UI / body font: "Inter" (Google Fonts weights 400, 500, 600, 700, 800; Tailwind `font-sans`)
  * Fonts loaded via Google Fonts: `https://fonts.googleapis.com/css2?family=Baloo+2:wght@600;700;800&family=Inter:wght@400;500;600;700;800&display=swap`
* **Logos & Screenshots:**
  * Favicon / app icon: `static/img/favicon.svg` — royal blue (`#1366B2`) rounded rectangle with white bubble "L+S" letterforms, a white swoosh, and a white dot (referenced as `{% static 'img/favicon.svg' %}` in `templates/base.html`)
  * Wordmark component: `templates/_logo.html` — "Learn" in brand blue, "Sasa" with a brand-colored swoosh underline and trailing dot; `variant="dark"` for white-on-blue surfaces
  * Canonical logo URL in Schema.org: `{% static 'img/favicon.svg' %}`
  * OG default image: referenced as `{% static 'img/og-default.png' %}` in `templates/base.html` (line 24)
* **Call to Action (End Screen):** "Launch your course today on LearnSasa"

## Draft 22-Second Voiceover Script
"Stop re-teaching the same MasterClass, and stop fighting PayPal roadblocks. Welcome to LearnSasa, the online school built for African creators. Publish your course once, monetize from day one without subscriber limits, and get paid directly via Mobile Money and local banks. Plus, every course includes a private student community; no messy WhatsApp groups needed. Launch your school today on LearnSasa".

## Source Reference Files
* Brand theme (colors, fonts, Tailwind config): `templates/base.html` (lines 52–68), `static/css/app.css`
* Logo SVG: `static/img/favicon.svg`
* Logo wordmark: `templates/_logo.html`
* Base layout: `templates/base.html`
* Route definitions: `courses/urls.py`, `community/urls.py`, `payments/urls.py`, `accounts/urls.py`, `schoolcore/urls.py`