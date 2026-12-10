# Notes — ao_zCpGfbo8 "How to Make a SaaS Product Demo Video in 5 Minutes (Using Claude)" (Supademo, 5:28)

**Mostly a product ad for Supademo** (interactive click-through demos, not a rendered video). Little about producing a motion-graphics video with code. Useful parts: the "aha moment" framing, Claude-as-editor via MCP for trimming/copy, and the video's own editing style.

## Tools / stack
| Tool | Role | Paid 3rd party? |
|---|---|---|
| Supademo Chrome extension | "Start capture" records the real HTML/CSS of each page you click (not pixels) → editable clickable replica; steps listed in editor; hotspots | yes (freemium) |
| Supademo AI | swap text everywhere (client names, company, numbers, logos) after recording; AI voice per step, editable lines, voice choice, voice cloning | yes |
| Supademo MCP connected to Claude (claude.ai, Opus 4.7 Adaptive in screen) | Claude reads the demo, suggests cuts/merges, rewrites hotspot copy, adds CTA, generates voiceover script | Supademo + Claude |
| Output | share link or embed under homepage hero | — |

## Workflow
1. Before tools: write down **the one thing a buyer must see happen** (the aha moment). Examples: drag task to Done and stats update; connect data source and first chart populates.
2. Record the workflow with the extension, clicking only the steps leading to the aha moment.
3. Clean text/PII; add AI voice narration per step.
4. Claude via MCP: (a) identify steps that don't serve the aha moment, suggest cut/merge so the demo lands **under 30 s**; (b) rewrite hotspots on remaining steps to point at the aha moment, **under 10 words each**.
5. Share link / embed.

## Prompt structure (paraphrased, seen on screen)
"Review this Supademo <id>. Goal: help [audience] quickly understand how [feature] works to [outcome]. Improve chapter and hotspot text so it is clear, succinct, benefits-focused. The AHA moment is [X]. Then generate an AI voiceover with voice 'Beth' per step, in a more narrative version than the written text so it reads well aloud. Add a contextual CTA in the final chapter linking to [URL]. Summarize proposed changes in a table before completing."
Pattern worth copying: goal + audience + explicit aha moment + length constraint + word caps + "narration more conversational than on-screen text" + "show a change table before applying".

## Editing style of this video itself (useful reference for our demo)
- Product screens shown as **floating browser-window mockups** (rounded corners, traffic-light dots, soft drop shadow) on a vivid **purple gradient** or soft pastel blurred-blob background; slow push-in/zoom.
- Clean rebuilt UI mock ("NovaLoop" kanban with stat cards 12 / 76%) rather than real screenshots — fake but crisp app with **cursor** moving and cards animating.
- Kinetic captions: word-group subtitles in rounded dark pill at bottom; key stats as big centered type on black ("In 2025 / 61% said no"), highlighted quote boxes (pink/magenta highlight "2% or less").
- Numbered end cards ("1 Share it as a link", "2 Grab the embed code") with centered text on gradient.
- Talking head intercut with screen segments; soft background music.

## Pitfalls / tips
- Hook with a problem stat in first seconds, then the aha moment ≤30 s into demo.
- Trim every step that doesn't "earn its place".
- On-screen copy ≤10 words per callout.

## Paid vs. ourselves
Supademo + its MCP + AI voice/cloning are paid and produce an interactive demo, not an MP4 — **not needed** for a hackathon video. We can reproduce the look with code: browser/phone frame mockups, gradient backgrounds, captions pills, stat cards, cursor animation — and reuse the aha-moment/≤30 s/≤10-word discipline and the "table of changes before applying" prompt pattern.
