# Notes — aI3GJhX8rQs "Claude Fable 5.2 Makes Insane Motion Graphics! (Full Workflow)" (Higgsfield AI, 12:16)

Sponsored/own-channel video by Higgsfield. Four projects, each built from a chat in the **Claude desktop app → Code tab** (Claude Code, local environment "This computer", project folder `motion-design`), model **Fable 5.2, effort "Extra high", permission mode Auto**. Claude writes code, renders MP4, and calls the **Higgsfield MCP** for generated assets (images "Soul 2.0", video "Seedance 2.5", voice, music, SFX). The render stack itself is never named on screen (no Remotion/GSAP mention); Claude just "makes the video in code" and returns an MP4. Prompts are in a blog post (not fetchable: page body is client-rendered).

## Tools / stack
| Piece | What | Paid 3rd party? |
|---|---|---|
| Claude Code (desktop Code tab), Fable 5.2 Extra high | writes script, art direction, code animation, renders, self-checks frames | Claude plan/tokens ($35–97 per video) |
| Higgsfield MCP — Soul 2.0 | character/photo generation (16 options for 2 credits) | yes |
| Higgsfield MCP — Seedance 2.5 | AI video clips (new camera angles of real footage; image→video; text→video) and **video→sound design** (upload silent cut at 480p, it returns SFX synced to picture) | yes |
| Higgsfield MCP — audio | voice-over (7 lines = 14 credits), music (2 variants of 34 s = 9.9 credits) | yes |
| Code (unspecified, likely HTML/SVG/3D rendered to frames + ffmpeg) | all text, shapes, kinetic type, 3D mouse built procedurally, contact sheets, muxing | free |

## The four "levels" and workflow
1. **2D explainer (30 s, life-insurance fake brand).** One prompt, no attachments. V1 without Higgsfield: motion OK but characters too simple, headings plain. V2: same story, characters generated in Soul 2.0 first (he picks among options), then Claude **redraws the picked characters in code** and animates them (hands/head turns frame-by-frame, rest smooth), handwritten headings, then VO + music via Higgsfield. Claude shows a todo list: redraw family in code → hand/head animation → headings → record VO → add music + mix → final render & check. ~2 h, ~$40 Claude + 26 credits.
2. **Podcast Reel (vertical 9:16, 4K) from raw footage.** Attached raw podcast mp4 + a style-reference video. V1 failed: asked for everything at once → generated angles got buried under text, and text looked like subtitles. Fix = **split into two jobs**: (a) generate new camera angles only (Seedance 2.5, cheap drafts at low res first), approve; (b) then motion-graphics text on top (keywords not subtitles, colors from reference, speaker cut out so words go behind his head, SFX). ~2 h, $35 + ~930 credits.
3. **3D product ad (gaming mouse "AKUMA", 30 s → 18 s).** No generated video at all: mouse, exploded layers, X-ray/see-through shot, logo all **built in code**. Sound designed via Seedance 2.5 from the finished silent cut. ~4 h, $97 + 63 credits.
4. **Launch video (Higgsfield, 20 s, 16:9 4K).** Brand kit = logo + colors + photos/clips + reference videos. Step 1: Claude studies site + Instagram, generates photos (Soul) and clips (Seedance), and produces **5 static SVG "design frames"** (title, images, img→video, text→video, tools) "as if made in Figma first", zipped. Approve frames. Step 2: separate prompt turns the frames into the animated film. Fix later: one-word change ("live"→"here", solid letters) done by a one-line edit — no re-render of generated footage needed because text is code. 3–4 h, ~$50 + 650 credits.
Totals: 12 h, $222 Claude, ~1,669 credits; 2–3 iterations each.

## Prompt structure (paraphrased; observed on screen)
Prompts are written as a **creative brief with labeled sections**:
- Opening line: what + "code-based" + duration + resolution/fps + aspect (e.g. 30 s, 1920×1080, 60 fps; or 16:9 4K). Tell Claude to invent name/script itself, "direct it and animate it yourself".
- **Style**: e.g. flat illustration of rounded shapes, no outlines, soft gradients, grainy shadows.
- **Colours**: explicit palette + accent + background (paper with fine grid / strict monochrome on black with one accent color that "exists only as light").
- **Motion**: lively and smooth, no hard cuts, shapes flow between scenes, pop-in with slight bounce, "time to read the text"; or for the ad: no static scenes, depth of field, real motion blur, hard cuts exactly on the beat; launch: nothing still for >1.5 s, camera movement so it feels 3D, Claude invents transitions.
- **Graphics over picture**: thin technical lines, monospaced small captions, large light numerals, captions anchored to object and never leave frame.
- **Sound**: effects only, every sound on its own visual event, no "atmosphere" beds; music dark/minimal (low drone, accents on cuts, no melody/drums), edit on the music grid, music clearly quieter than SFX; sharp sounds land within one frame of their event; **show cost and wait for my "yes" before spending**.
- **Self-check**: "Check the result yourself": contact sheet, frames on cuts and inside short events, A/V sync, loudness; send MP4 and say what it couldn't judge by ear/eye. "Working version first, polish afterwards."
- Process control lines: "No sound for now: send picture-only first, we'll add sound after my notes." "Don't ask questions: if something is missing, decide yourself."
- Revision prompts also sectioned: CAMERA / SEE-THROUGH / LENGTH / SOUND with precise timecodes ("start at 0:03, after the clicks go straight to the logo, ~20 s").

## Rendering / QA
- Claude renders MP4 itself; for review it builds **contact sheets** (1 frame/s of whole cut + 20 dense frames inside a fast move, e.g. 5.5–8.5 s) and reads them. That is how it "watches".
- Claude **cannot watch motion or hear sound** — human must review pacing (he noticed the camera moved too slowly) and audio.
- Cheap drafts: generated clips at low res (480p) for sound pass; final in 4K.
- Text/shapes as code (SVG/vector) stay sharp in 4K and are trivially editable.

## Audio handling
- VO: Higgsfield TTS line by line; Claude records one line first so you can approve the voice.
- Music: generated (2 variants), cut to edit points.
- SFX: draft SFX "in code" (synthesized) first, then Seedance 2.5 video-to-audio pass on the silent cut with a timecoded event list (wheel steps, speed ramps, scan, clicks, logo hit); Claude conforms sound to picture (≤1 frame).
- Mixing done by Claude (ffmpeg-type), music below SFX.

## Design techniques seen
- Kinetic typography: keyword-only bold captions, highlight words in accent color, text behind subject (needs segmentation).
- Tech-HUD overlays: thin lines, mono captions (FIG. 01, model code), big light numerals counting (800 → 30 000 DPI), labels anchored to exploded parts.
- Camera: speed ramps alternating with calm moves; push-in from search bar into site; 3D depth; hard cuts on beat; logo pack shot end card.
- Palette discipline: one accent color; neon glow without blowing to white.
- Brand fidelity: study site/social for colors, fonts, how text moves.

## Pitfalls / tips (his "rules")
1. **Assets first** — generate/approve characters/images before animating.
2. **One job at a time** — don't ask for footage + graphics + sound in one prompt.
3. **Design frames first, then the film** (static SVG keyframes approved like Figma comps).
4. Keep text in code so late copy changes are 1-line edits.
5. Ask for cost before any paid generation; drafts cheap.
6. Most of the time is waiting; context accumulates, so later clips in same chat are faster.

## Paid vs. do-it-ourselves (for Tanda Clara)
- Needs Higgsfield (paid): AI characters, AI camera angles, AI video clips, Seedance sound design, its TTS/music. **We can skip all of it**: our content is a mobile UI, which is better rebuilt in code.
- Ourselves with code: design frames in SVG/HTML, all animation and kinetic type, contact-sheet QA, synthesized/royalty-free SFX placed on event timecodes, music bed from free library, VO via free/own TTS or own voice, ffmpeg mix. The prompt structure (brief sections + self-check + "picture first, sound after notes") transfers directly.
