# Hyperframes Composition Brief: LearnSasa

## Objective
Create a short launch-style brag video for LearnSasa, the African online school platform.

## Output
- Composition directory: `brag-output-2026-11-15-142956/composition/`
- Rendered video: `brag-output-2026-11-15-142956/brag.mp4`
- Format: landscape — 1920x1080
- Duration: 20 seconds

## Source Material
- Project root: `c:\Users\bbsab\OneDrive\Documents\HOLOGRAM DIGITAL\ONLINE SCHOOL`
- Primary files read: README.md, templates/courses/home.html, templates/courses/course_detail.html, templates/courses/dashboard.html, static/css/app.css, templates/console/base.html
- Product name: LearnSasa
- Tagline / strongest claim: "Learn from Africa's best. Teach what you know."
- Key UI or visual moment to recreate: course card with GHS price + "Enroll Now" + "Secure checkout via Paystack"; Creator Studio stat cards (students, gross sales, earnings after 10% fee, payout)
- Copy that must appear verbatim:
  - "LearnSasa"
  - "Learn from Africa's best. Teach what you know."
  - "Enroll Now"
  - "Secure checkout via Paystack"
  - "Private course communities"
  - "Request a Payout"

## Creative Direction
- Tone preset: app-store
- Creative direction: clean feature-card launch film, corporate but not boring
- Interpretation: medium-weight title case, smooth slide/wipe transitions, one feature per scene, feature-card name + 1-2 supporting details, restrained energy, readable holds
- Angle: treat LearnSasa like a real shippable product; lead with name + tagline, then three genuine UI moments quoted from the site
- Hook: product name + tagline, clean and centered (0-3s)
- Outro / punchline: dual CTA "Start Learning" + "Become a Creator", then LearnSasa name held (15-20s)
- Avoid: generic SaaS language, abstract filler visuals, unrelated visual redesign

## Visual Identity
- Background: #F3F4F6 (gray-100); hero navy gradient #1366B2 → #0D4E8C
- Text: #111827 primary; #6B7280 secondary
- Accent: #1366B2 brand; #FCD116 gold
- Display font: Baloo 2 (fallback Inter); Body font: Inter
- Visual references from the project: royal-blue tile logo mark (white L+S), course card, Creator Studio stat cards, gold CTAs

## Storyboard
Scene summary:
1. Hook — 3s — "LearnSasa" + typed tagline "Learn from Africa's best. Teach what you know."
2. Reveal: Enroll — 4s — course card, GHS price, "Enroll Now", "Secure checkout via Paystack"
3. Highlight: Community — 4s — "Private course communities"
4. Highlight: Creator earnings — 4s — Creator Studio earnings after 10% fee, "Request a Payout"
5. Outro — 5s — "Start Learning" + "Become a Creator" CTAs, then LearnSasa name held

## Audio
- Audio role: warm professional bed, feature-benefit narration voiceover (Kokoro via --voice)
- Audio arc: music bed fades in at 0s, ducks under narration, swells on outro logo, fades at end
- Music: happy-beats-business-moves-vol-1-by-ende-dot-app.mp3
- Music treatment: low volume under voiceover, slight swell on outro, fade out at 20s
- Music cue guidance: bundled preset cues/strong-cues available; strong cues at 16.02s, 17.02s, 18.52s, 20.02s; target course-card reveal (~6s) and outro logo (~18s) near strong cues within ±0.15s
- Audio-reactive treatment: subtle; hero glow and product card presence breathe with music RMS/bass, no waveform bars
- Audio-coupled moments:
  - Scene 1 hook — type tagline with subtle key ticks
  - Scene 2 course card reveal — beat-aligned entrance
  - Scene 5 outro logo — final logo hit
- SFX selection guidance: sparse, professional restraint; motion-matched card/enroll sounds; sit under music bed
- SFX analysis guidance: assets/sfx/sfx-analysis.md present; use lower high-frequency-risk sounds for repeated or polished moments
- Exact SFX choice: Hyperframes chooses filenames, timestamps, density, and volume based on implemented animation
- Audio files: copy chosen music and Hyperframes-selected SFX into `composition/assets/`

## Hyperframes Instructions
Load the composition-building Hyperframes skills — hyperframes, hyperframes-registry, media-use, hyperframes-cli. /brag is its own workflow: skip the hyperframes storyline step; don't read references/types/* or references/story.md; don't propose storylines; don't write a SPEC.md. The brag plan and composition brief replace them. Run `npx hyperframes check` as the single pre-render gate, fix all errors, then render.
