# Brag Plan: LearnSasa

## What is this app?
LearnSasa is an online school platform built for African creators — publish courses once, monetize from day one with zero subscriber minimums, get paid via Mobile Money and local banks, and every course includes a private student community. Formerly "Sukuu", rebranded as LearnSasa.

## The angle
Clean, feature-forward, app-store tone. No corporate fluff — just the product's own claims: Mobile Money payouts, no PayPal/Stripe roadblocks, private communities replacing WhatsApp groups, record-once-earn-repeatedly. The hook lands on the PayPal roadblock frustration because it's the most immediate pain for African creators.

## Hook (first 2-3 seconds)
Open on the LearnSasa brand mark (royal blue `#1366B2` rounded tile with white bubble "LS", from `static/img/favicon.svg`) slamming in full-screen, then the line: "Stop fighting PayPal roadblocks." — stated seriously, then the product name reveals.

## Key moments (the middle)
- Creator Studio dashboard at `/courses/dashboard/` [templates/courses/dashboard.html]
- Checkout modal at `/payments/checkout/course/<slug>/` [templates/payments/pay_modal.html] — Mobile Money and bank payments, no PayPal/Stripe
- Course player at `/courses/<slug>/` [templates/courses/course_detail.html] — structured lessons, distraction-free
- Private course community at `/community/<course_slug>/` [templates/community/community.html] — posts, likes, creator pins

## Outro / punchline
The CTA slams in: "Launch your course today on LearnSasa" — clean, feature-forward, matching the app-store tone.

## User flow worth showing
Entry → key action → result: Creator lands on dashboard → uploads lessons & publishes → student enrolls via Mobile Money → learns in course player → connects in private community. This 4-beat flow maps directly to DEMO_BRIEF scenes 1-4.

## Tone
- Preset: `app-store`
- Creative direction: clean feature-card launch video for an African edtech platform
- Interpretation: 4-6 scenes, each scene shows the product name or feature name with 1-2 supporting details; clean slide/wipe transitions (0.35-0.45s); feature-benefit voice in present tense; no aggression, no generic SaaS language

## Format: landscape — 1920x1080
## Duration: ~20 seconds

## Visual identity (from the project)
- Background: `#f8fafc` (bg-gray-50, from `templates/base.html` line 3) — app body; `#1366B2` for hero/footer surfaces
- Accent: `#1366B2` (brand/navy royal blue, Tailwind `brand` / `navy`)
- Accent 2: `#FCD116` (gold, Tailwind `gold`)
- Text: `#1f2937` (gray-800, from `templates/base.html` line 74)
- Display font: "Baloo 2" (Google Fonts weights 600, 700, 800; Tailwind `font-display`) — headings
- Body font: "Inter" (Google Fonts weights 400, 500, 600, 700, 800; Tailwind `font-sans`) — UI text
- Strongest visual element: the LearnSasa favicon/icon (`static/img/favicon.svg`) — royal blue tile, white bubble "L+S", swoosh, dot

## Share copy (draft)
LearnSasa is now live. Publish courses once, get paid via Mobile Money, and keep students in private communities — no PayPal, no WhatsApp groups needed.

## Audio direction
- Role: warm professional bed with tasteful SFX on cuts and reveals
- Music: bundled music bed (CC BY 4.0, Sascha Ende), smooth corporate feel
- Music treatment: start at 0.0s, low volume under voiceover, swell slightly on final CTA, fade under at end
- Music cue guidance: detect at composition via `hyperframes beats` or bundled cue preset; 1-3 strong cues for major visual moments (hook, each scene transition, final CTA)
- Audio-reactive treatment: subtle; hero glow and product card presence breathe with RMS/bass; no waveform bars
- SFX posture: sparse, motion-matched; one interface click per scene transition, one soft impact on logo slam
- Audio-coupled moments: hook line types out (key ticks), each scene card slides in (soft interface bong), final CTA lands (clean impact)
- Restraint rule: no chaotic density; app-store tone means polished restraint over loudness

## Audio planning
Include a warm corporate music bed + 4-5 tasteful SFX. Leave exact SFX filenames and timestamps to Hyperframes during composition, matched to the implemented animation. For app-store tone: polished restraint, sparse cues, music fades under final logo.

## Storyboard

### Scene 1 — Brand Hook — 3s
LearnSasa favicon slams in on `#1366B2` background; "Stop fighting PayPal roadblocks." types out in Baloo 2 display font; voiceover begins.
Sequential/interaction: logo slam, then text types character by character
Audio intent: serious but not heavy; clean impact on logo, subtle key ticks on typing
Audio-coupled idea: logo slam impact + typing key ticks

### Scene 2 — Creator Studio — 4s
`/courses/dashboard/` UI card: "Publish once, sell immediately." Creator uploads lessons, sets price, launches course.
Sequential/interaction: course card slides in, upload progress bar fills, publish button activates
Audio intent: professional, confident
Audio-coupled idea: soft interface bong on card entry

### Scene 3 — Local Checkout — 4s
`/payments/checkout/course/<slug>/` pay modal: Mobile Money / bank, Paystack inline modal, no PayPal/Stripe.
Sequential/interaction: checkout modal slides in, payment method toggles (card → MoMo → bank), amount updates
Audio intent: frictionless, local
Audio-coupled idea: method toggle clicks

### Scene 4 — Course Player — 4s
`/courses/<slug>/` curriculum: modules → lessons with video/audio/materials, progress tracking.
Sequential/interaction: lesson list reveals module by module, play button pulses, progress checkmarks tick on
Audio intent: focused, distraction-free
Audio-coupled idea: lesson cards slide in one by one

### Scene 5 — Private Community — 3s
`/community/<course_slug>/` discussion hub: posts, likes, creator pins — no WhatsApp/Telegram.
Sequential/interaction: post card slides in, like heart taps, pin badge appears
Audio intent: community, connected

## Audio planning
Include a warm corporate music bed + 4-5 tasteful SFX. Leave exact SFX filenames and timestamps to Hyperframes during composition, matched to the implemented animation. For app-store tone: polished restraint, sparse cues, music fades under final logo.

## Handoff posture
- Good: "Recreate the LearnSasa dashboard card with royal blue `#1366B2` accent and Baloo 2 display type."
- Good: "Show the Mobile Money checkout toggle — card, MoMo, bank — no PayPal logos."
- Avoid: "Use a GSAP timeline with this selector."
- Avoid: Generic SaaS language like "streamline your workflow."

## Transition vocabulary
app-store → Slide, smooth wipe (0.35-0.45s). Nothing dramatic.
Audio-coupled idea: like heart tap sound

### Scene 6 — Outro CTA — 2s
"Launch your course today on LearnSasa" full-screen on brand blue; brand mark returns.
Sequential/interaction: none — clean hold
Audio intent: confident close
Audio-coupled idea: final clean impact