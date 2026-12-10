# Notes — aUByepcCjb8 "Claude Fable Just Changed SaaS Animation Forever" (TomsProject, 7:35)

Video editor (After Effects background) tests whether Claude can replace AE for a short SaaS animation. Not sponsored. Uses **Claude desktop chat (not Claude Code)**, model **Fable 5, effort High** (says Sonnet/Opus also work, cheaper). Output stack: **Remotion** (React video framework). Free downloads (Google Drive link in description): his prompt, a custom skill **`saas-remotion-animator`**, demo project. Final result: ~14.7 s, 3840×2160, 30 fps, 3 scenes. Audio: none at all.

## Tools / stack
| Piece | Role | Paid? |
|---|---|---|
| Claude app chat, Fable 5 High | writes whole Remotion project, test-renders frames + short MP4 in its sandbox, returns a **zip** | Claude plan (ran into extra-usage credits) |
| Remotion (npm) | `npm install`, `npx remotion studio` (localhost:3000 preview with timeline of `<TransitionSeries>` / `<TS.Sequence>`), render dialog | free for individuals/small teams (company license above threshold) |
| `@remotion/motion-blur` `CameraMotionBlur`, `@remotion/transitions` (`slide from-right`), `Easing`, `spring` | look polish | free |
| zod | `npx remotion upgrade` then add zod → Props panel in Studio shows editable params (offset, scale, images) | free |
| Custom Claude skill (`saas-remotion-animator`) | encodes setup + patterns: continuous slide transitions, CameraMotionBlur gotcha, design tokens, spring timing, blur parameters | free download |

## Workflow
1. Paste scene-by-scene prompt (below) → Claude builds project, renders verification frames from every scene + a transition frame + short test MP4 in its sandbox, packages zip + README.
2. Download zip → terminal: `cd folder`, `npm install`, `npx remotion studio`. (Claude sandbox can't expose a live port, hence local studio.)
3. Review in Studio; install zod for prop controls; replace placeholder images via `public/` assets.
4. Upload the skill (slash → add file / or `/saas-remotion-animator`) and either rerun the prompt with the skill or say in the same chat "now use this skill to make the animation better".
5. v2 zip → same install → Render button (Studio render dialog: Video tab, codec H.264, frame range 0–440, output `out/SaasDemo.mp4`), or CLI.
- He notes the better path is **Claude Code in a terminal inside the project** so it edits files live (no re-download/unzip loop).

## Prompt structure (paraphrased from screen)
- Header: "Use Remotion to build a 4K (3840x2160, 30fps) SaaS-style product demo animation with three scenes." If the skill is available, use it for setup and patterns (continuous slide transitions, CameraMotionBlur gotcha, design tokens). No titles/text overlays except where noted.
- SCENE 1 — Glowing search bar: dark background; stadium-shaped search bar with glowing colored border and ambient glow bleeding behind; simulated typing with blinking caret; no other text.
- SCENE 2 — Rotating image carousel: coverflow ring of cards (image + short label) on an ellipse, front cards bigger/sharper, back cards smaller/dimmer/blurred; spins in fast then eases to full stop (not infinite loop); motion blur via CameraMotionBlur fading as rotation slows; **data-driven**: array at top of file (name + image path) using `<Img>` + `staticFile()` from `public/`, so images swap without touching animation logic.
- SCENE 3 (partly off-screen) — a whip/slide to a grayscale portrait on a light grid canvas.
- Pattern: bullet list per scene, describing shape, glow, motion, easing, what must NOT appear.

## What Claude produced (from its replies)
- Static radial-gradient backdrop + vignette in `Main.tsx` **outside** the `TransitionSeries`; scenes render transparent so only foreground pans → transitions read as one continuous camera pan. Same `slide from-right` 12 frames (0.4 s) both transitions, no blur on transitions.
- Carousel: `CARDS` array; rotation with `Easing.out(Easing.poly(4))`, two full revolutions ending at zero velocity.
- Tokens: colors/fonts in `src/theme.ts`, durations at top of `Main.tsx`.
- Render: `npm run render` (H.264, CRF 16) or `npx remotion render SaasDemo out/master.mov --codec=prores --prores-profile=4444` for a mezzanine file for AE/Premiere.

## Key technical gotcha (found by the skill)
- **CameraMotionBlur only blurs motion computed with `useCurrentFrame()` inside its own subtree.** v1 computed rotation in the parent and passed baked styles → blur samples identical → no blur (Claude proved it numerically: pixel diff 0.41/255 vs 3.94/255 after fix). Fix: move the frame-dependent math into a child rendered inside `<CameraMotionBlur>`.
- Skill parameters: shutter angle 270→200, samples 8→12 (guidance 180–220°, 10–12 samples). Blur scene renders ~8–12× slower; drop samples to 4 for drafts.
- Replaced linear timing with `springTiming({damping: 200})` for organic transition settle.
- Blur is not visible while scrubbing the Studio timeline (inter-frame by nature) — play or render to check.
- Claude also claimed blur worked in v1 when it didn't: **verify claims with renders/diffs**.

## Design techniques
Dark premium SaaS look: near-black radial gradient + subtle grid + vignette; neon gradient glow borders; typing caret; 3D coverflow with depth cues (scale, dim, blur); motion blur on fast moves; continuous lateral camera pan between scenes; ease-out deceleration to rest; text minimal.

## Pitfalls / opinions
- Slow generation (first project; many users). Can run in background/batch multiple projects.
- Grid animation was weak; author wanted a slow scale/zoom ("slow scale") on scenes — ask explicitly.
- Taste still matters: an animator knows which elements/scenes to ask for; result is decent, AE can still do better.
- Zip/download loop is friction → use Claude Code locally.

## Paid vs. ourselves
Everything here is free/code except Claude usage itself. Remotion is free for small teams. Skill is just a markdown file — we can write our own (Remotion patterns + our brand tokens).
