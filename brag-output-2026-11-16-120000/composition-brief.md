# Hyperframes Composition Brief: LearnSasa

## Objective
Create a short launch-style brag video for LearnSasa, the African online school platform, using the app-store tone and the DEMO_BRIEF.md 4-scene structure with voiceover.

## Output
- Composition directory: `brag-output-2026-11-16-120000/composition/`
- Rendered video: `brag-output-2026-11-16-120000/brag.mp4`
- Format: landscape — 1920x1080
- Duration: ~20 seconds

## Source Material
- Project root: `c:\Users\bbsab\OneDrive\Documents\HOLOGRAM DIGITAL\ONLINE SCHOOL\`
- Primary files read: `templates/base.html`, `static/css/app.css`, `static/img/favicon.svg`, `templates/_logo.html`, `README.md`, `DEMO_BRIEF.md`, `courses/urls.py`, `community/urls.py`, `payments/urls.py`, `templates/courses/dashboard.html`, `templates/payments/pay_modal.html`, `templates/courses/course_detail.html`, `templates/community/community.html`
- Product name: LearnSasa
- Tagline / strongest claim: "Publish, monetize, and teach courses built for Africa, with Mobile Money payouts and built-in student communities."
- Key UI or visual moment to recreate: LearnSasa brand mark (royal blue `#1366B2` tile, white bubble "LS", from `static/img/favicon.svg`)
- Copy that must appear verbatim:
  - "Stop fighting PayPal roadblocks."
  - "Launch your course today on LearnSasa"
  - "LearnSasa"

## Creative Direction
- Tone preset: `app-store`
- Creative direction: clean feature-card launch video for an African edtech platform
- Interpretation: 4-6 scenes, each scene shows the product name or feature name with 1-2 supporting details; clean slide/wipe transitions (0.35-0.45s); feature-benefit voice in present tense; no aggression, no generic SaaS language
- Angle: Hook on PayPal roadblock frustration, reveal LearnSasa as the African alternative with Mobile Money payouts and private communities
- Hook: LearnSasa favicon slams in, "Stop fighting PayPal roadblocks." types out
- Outro / punchline: "Launch your course today on LearnSasa" full-screen on brand blue
- Avoid:
  - Generic SaaS language ("streamline your workflow")
  - Abstract filler visuals
  - Unrelated visual redesign

## Visual Identity
- Background: `#f8fafc` (bg-gray-50) — app body; `#1366B2` for hero/footer surfaces
- Text: `#1f2937` (gray-800)
- Accent: `#1366B2` (brand/navy royal blue)
- Accent 2: `#FCD116` (gold)
- Display font: "Baloo 2" (Google Fonts weights 600, 700, 800) — headings
- Body font: "Inter" (Google Fonts weights 400, 500, 600, 700, 800) — UI text
- Visual references from the project: `static/img/favicon.svg` (royal blue tile, white bubble L+S, swoosh, dot), `templates/_logo.html` wordmark

## Storyboard
Scene summary:
1. Brand Hook — 3s — LearnSasa favicon slams in on `#1366B2` background; "Stop fighting PayPal roadblocks." types out in Baloo 2
2. Creator Studio — 4s — `/courses/dashboard/` UI card: publish once, sell immediately; upload progress bar fills
3. Local Checkout — 4s — `/payments/checkout/course/<slug>/` pay modal: Mobile Money / bank, Paystack inline, no PayPal/Stripe
4. Course Player — 4s — `/courses/<slug>/` curriculum: modules → lessons with video/audio/materials
5. Private Community — 3s — `/community/<course_slug>/` discussion hub: posts, likes, creator pins
6. Outro CTA — 2s — "Launch your course today on LearnSasa" full-screen on brand blue

## Audio
- Audio role: warm professional bed with tasteful SFX on cuts and reveals
- Audio arc: low under voiceover, swells on final CTA, fades under at end
- Music: bundled music bed (CC BY 4.0, Sascha Ende), smooth corporate feel
- Music treatment: start at 0.0s, low volume under voiceover, swell slightly on final CTA, fade under at end
- Music cue guidance: detect at composition via `hyperframes beats` or bundled cue preset; 1-3 strong cues for major visual moments (hook, each scene transition, final CTA)
- Audio-reactive treatment: subtle; hero glow and product card presence breathe with RMS/bass; no waveform bars
- Audio-coupled moments:
  - Scene 1 — logo slam impact + typing key ticks
  - Scene 2 — soft interface bong on card entry
  - Scene 3 — method toggle clicks
  - Scene 4 — lesson cards slide in one by one
  - Scene 5 — like heart tap sound
  - Scene 6 — final clean impact
- SFX selection guidance: sparse, motion-matched; one interface click per scene transition, one soft impact on logo slam
- SFX analysis guidance: use lower high-frequency-risk sounds for repeated or polished moments
- Exact SFX choice: Hyperframes should choose filenames, timestamps, density, and volume based on the implemented animation
- Audio files: copy the chosen music and any Hyperframes-selected SFX into `<output-dir>/composition/assets/`

## Hyperframes Instructions
Load the Hyperframes skills — `hyperframes` (composition contract + `data-*` timing, `references/format.md`; motion, eases and seek-safe keyframes in `references/motion.md`; look in `references/look.md`), `hyperframes-registry` (ready-made effects, transitions, titles), `media-use` (music, SFX, audio-reactive data), and `hyperframes-cli` (lint/check/render). /brag is its own workflow — skip the `hyperframes` storyline step: don't read `references/types/*` or `references/story.md`, don't propose storylines, and don't write a `SPEC.md`. The brag plan and composition brief replace them, including the LOOK line `references/look.md` asks for. Also skip its `usage`, `history`, `feedback` and REVIEW.md steps; `check` is brag's gate. Do not route into its generic launch-video workflow.

Pass Hyperframes the composition brief, the brag plan, and the source files it should reference. Let Hyperframes choose the implementation details. Run Hyperframes check (the single gate before render). Render to `<output-dir>/brag.mp4`. Keep creation and rendering local.