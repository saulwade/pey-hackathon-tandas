# Tanda Clara demo video — motion + audio stack research (2026-12-09)

Local checks run on this Mac: Homebrew `ffmpeg` 8.1 (9.1 available) has `loudnorm`, `sidechaincompress`, `amix`, `adelay`, `afade`, `acompressor` but **no `drawtext`, no `subtitles`/`ass`** (no libass/freetype). `ffmpeg-full` 9.1 is available as a **keg-only** formula (installs alongside, does not conflict). Node v24.11 (>= 22.19 required by HyperFrames). `say` has es_MX voices: Paulina, Eddy, Flo, Reed, Rocko, Sandy, Shelley, Grandma/Grandpa.

Existing pipeline: `pey-hackathon-kit/video/motion/render.py` = Playwright screenshot per frame after `setT(t)` -> PNG -> ffmpeg x264. Deterministic for CSS/GSAP driven by `setT`, but: no audio, embedded `<video>` (phone recordings) will NOT be frame-accurate (needs per-frame seek or ffmpeg overlay), slow (PNG screenshots).

## 1. Framework comparison

| | Remotion 4.x | HTML+GSAP+Playwright (current) | Motion Canvas | HyperFrames (HeyGen) |
|---|---|---|---|---|
| License | Free for individuals & orgs <=3 people, full features, commercial OK; 4+ people need Company License | Yours | MIT | Apache-2.0 |
| Authoring | React/TSX, `useCurrentFrame`, `interpolate`, `spring` | HTML/CSS/GSAP | TS generators, canvas | HTML/CSS + GSAP/Lottie/WAAPI (paused timeline on `window.__timelines`) |
| Audio | `<Audio>` (`@remotion/media`) inside `<Sequence from=…>` -> SFX at exact frames; volume, trim, mixed at render | none (do in ffmpeg) | FFmpeg exporter has "include audio"; reports of video audio missing | `<audio data-start data-duration data-volume>` mixed by producer |
| Embedded MP4 | frame-accurate (`<Video>`/`OffthreadVideo`) | not frame-accurate | possible | seekable media supported |
| Transitions | `@remotion/transitions` `TransitionSeries` (fade/slide/wipe…) | hand-rolled | hand-rolled | catalog blocks |
| Captions | `@remotion/captions`: `parseSrt`, `createTikTokStyleCaptions`, `serializeSrt` | hand-rolled DOM | manual | caption blocks/skill |
| Agent support | official skills `npx skills add remotion-dev/skills` (remotion-best-practices) | none | none | official skills + Claude Code plugin |
| Maturity | very mature, huge corpus | DIY | stable but slow-moving; FFmpeg exporter "relatively new" | young (2026), fast-moving |
| Determinism | yes (frame = f(frame)) | yes if all anim via setT | yes | yes (seek per frame, golden tests) |

**Recommendation: Remotion** (team <=3 -> free). Reasons: frame-accurate phone MP4s + SFX/music/VO placed by frame in the same timeline, TransitionSeries, SRT captions burned in as React text (no libass needed), official Claude skills, `npx remotion render` one command, deterministic. Port existing GSAP scenes either by rewriting with `interpolate/spring` or wrapping GSAP timelines with `tl.seek(frame/fps)` (paused timeline).
**Fallback A (lowest change):** keep render.py for motion clips, do composition/audio/subs in `ffmpeg-full`. **Fallback B:** HyperFrames if you want to keep HTML+GSAP almost as-is (Apache-2.0, agent-first), accepting youth risk. Motion Canvas: not recommended (audio export weaker, no agent tooling). Anthropic: no first-party video skill; use Remotion's or HyperFrames' skills inside Claude Code.

Install (Remotion):
```
npx create-video@latest tanda-video   # blank TS template (or: bun create video)
cd tanda-video
npx remotion add @remotion/media @remotion/transitions @remotion/captions   # versions pinned to remotion
npx skills add remotion-dev/skills     # Claude Code skill (remotion-best-practices)
npx remotion studio                    # preview
npx remotion render MainComp out/tanda.mp4 --codec=h264 --crf=18
```
(If `remotion add` unavailable: `npm i @remotion/media @remotion/transitions @remotion/captions --save-exact` with same version as `remotion`.)
HyperFrames: `npx hyperframes init my-video && npx hyperframes preview && npx hyperframes render`; skills `npx skills add heygen-com/hyperframes`.

Sources: https://www.remotion.dev/docs/license/faq , https://www.remotion.dev/docs/license/pricing , https://www.remotion.dev/docs/audio , https://www.remotion.dev/docs/captions/parse-srt , https://remotion.dev/docs/captions/create-tiktok-style-captions , https://www.remotion.dev/docs/agents/skills , https://github.com/heygen-com/hyperframes , https://developers.heygen.com/hyperframes-overview , https://motioncanvas.io/docs/rendering/video , https://github.com/motion-canvas/motion-canvas/discussions/826

## 2. Audio sources & licensing

- **YouTube Audio Library** (Studio > Audio Library): only source YouTube itself calls safe; some tracks require attribution (shown per track; paste in description). https://support.google.com/youtube/answer/3376882
- **Pixabay** music/SFX: free, commercial, no attribution. Some tracks are registered in Content ID (shield icon) -> claim possible; dispute with the license certificate (download while logged in). Avoid shield tracks for a judged video. https://mubert.com/blog/pixabay-music-licence-content-id-claims (vendor blog; verify on pixabay.com/service/license-summary)
- **Mixkit**: SFX + music free, commercial, YouTube OK, no attribution (Mixkit FAQ). https://mixkit.co/terms/ , https://mixkit.co/llm-info/
- **Freesound**: filter License = CC0 (no credit). CC-BY requires credit (author, title, link, license). **Never CC-BY-NC** for public/potentially commercial use. https://audiocommons.github.io/2019/01/04/cc-licenses.html
- Don'ts: no commercial songs, no "royalty-free" YouTube channels' rips, no tracks without a license page; keep a `CREDITS.txt` with URL + license for each asset.
- **Procedural SFX (zero licensing risk)** with Python numpy -> WAV:
  - click: 3–8 ms noise burst, exp decay, high-pass ~2 kHz.
  - pop: sine sweep 600->200 Hz over 60 ms, exp envelope.
  - whoosh: white/pink noise 300–600 ms, band-pass sweeping 300 Hz->4 kHz, raised-cosine envelope, slight stereo pan.
  - success chime: 2–3 sine/triangle partials arpeggio (e.g. C6-E6-G6, 80 ms apart), each with 1 s exp decay + light reverb (`aecho=0.8:0.7:40|70:0.25|0.15`).
  - ffmpeg can also synth: `ffmpeg -f lavfi -i "sine=f=880:d=0.15" -af "afade=t=out:st=0.02:d=0.13" pop.wav`; `anoisesrc=d=0.5:c=pink` + `bandpass` + `afade` for whoosh.
  - Remotion alternative: put WAVs in `public/sfx/` and place with `<Sequence from={f}><Audio src={staticFile('sfx/pop.wav')} volume={0.6}/></Sequence>`.

## 2b. ffmpeg mixing patterns (Homebrew ffmpeg already has these filters)

Place SFX at exact ms (adelay uses ms; `all=1` for all channels):
```
ffmpeg -i music.mp3 -i vo.wav -i whoosh.wav -i pop.wav -i chime.wav -filter_complex "
[2:a]adelay=4200:all=1,volume=0.7[s1];
[3:a]adelay=12850:all=1,volume=0.6[s2];
[4:a]adelay=95000:all=1,volume=0.8[s3];
[1:a]asplit=2[vo][vokey];
[0:a]volume=0.35,afade=t=in:d=1.5,afade=t=out:st=176:d=4[m];
[m][vokey]sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400:makeup=1[mduck];
[mduck][vo][s1][s2][s3]amix=inputs=5:normalize=0:duration=first[mix]" -map "[mix]" -ar 48000 mix.wav
```
(`normalize=0` stops amix from dividing volumes by input count; ducking ~ -8 to -12 dB under voice.)
Loudness, 2-pass, YouTube target -14 LUFS integrated, -1 dBTP:
```
ffmpeg -i mix.wav -af loudnorm=I=-14:TP=-1:LRA=11:print_format=json -f null - 2> ln.txt
# read measured_I, measured_TP, measured_LRA, measured_thresh, target_offset from ln.txt, then:
ffmpeg -i mix.wav -af loudnorm=I=-14:TP=-1:LRA=11:measured_I=..:measured_TP=..:measured_LRA=..:measured_thresh=..:offset=..:linear=true -ar 48000 mix_norm.wav
```
Or `pip install ffmpeg-normalize` -> `ffmpeg-normalize mix.wav -t -14 -tp -1 -o mix_norm.wav`.
Mux: `ffmpeg -i video.mp4 -i mix_norm.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest final.mp4`.
Sources: https://dev.to/masonwritescode/two-pass-loudness-normalization-with-ffmpeg-loudnorm-the-right-way-1nm3 , https://github.com/slhck/ffmpeg-normalize , https://ffmpeg.org/ffmpeg-filters.html#sidechaincompress , https://ffmpeg.org/pipermail/ffmpeg-user/2018-August/040933.html , https://en.wikipedia.org/wiki/Audio_normalization

## 3. Voice-over (Mexican Spanish)

1. **Record yourself** (best authenticity for judges; zero licensing). QuickTime/phone, quiet room, 48 kHz; clean with `highpass=f=80,afftdn,acompressor` then loudnorm.
2. **macOS `say -v Paulina`** (es_MX, also Eddy/Flo/Reed…): Apple's macOS SLA allows system voices only for "personal, non-commercial" original content and forbids publishing/distributing recordings -> **do not use for a public YouTube video**; OK for scratch timing track. https://www.apple.com/legal/sla/ , https://discussions.apple.com/docs/DOC-250005658
3. **OpenAI TTS** (gpt-4o-mini-tts / tts-1-hd; instructable "acento mexicano"): commercial use allowed, but policy **requires disclosing the voice is AI-generated** (add on-screen "Voz generada con IA" + description). https://developers.openai.com/api/docs/guides/text-to-speech , https://openai.com/policies/service-terms/
4. **ElevenLabs**: free plan = no commercial use and attribution required ("elevenlabs.io" in title); paid (Starter ~$6/mo) = commercial use. Has es-MX voices. https://elevenlabs.io/docs/help-center/legal/can-i-publish-the-content-i-generate-on-the-platform
**Subtitle sync:** generate VO per sentence (one file per subtitle line) -> durations via `ffprobe -show_entries format=duration` -> build SRT and scene timings from cumulative durations (perfect sync, no ASR). If recording yourself: `pip install openai-whisper` (or whisper.cpp) `whisper vo.wav --language es --output_format srt --word_timestamps True`, then hand-correct. In Remotion: `parseSrt` -> render captions; `createTikTokStyleCaptions` for word-highlight.

## 4. Motion-design rules for SaaS/product demos

1. Hook in first 3–5 s: the payoff shot (QR scanned -> "Pagado ✓" + money counter), then title. Structure for 3:00: Hook 0:00–0:10 · Problem (human, concrete, numbers) 0:10–0:35 · Solution one-liner 0:35–0:50 · Live proof with real phone recordings 0:50–2:05 · Tech/architecture (CoDi, security) 2:05–2:35 · Impact/business + close/CTA 2:35–3:00. (Devpost: ~3 min, problem->solution->demo->impact.)
2. Cut/beat every 2–4 s in motion sections; let real screen recordings breathe 4–8 s but punch-in/zoom to the relevant UI.
3. Easing: never linear for UI. Entrances ease-out (cubic-bezier(0.16,1,0.3,1) "expo-out"), exits ease-in, 250–500 ms; springs (damping ~12–20) for pops/checkmarks; stagger 40–80 ms for lists/words.
4. Typography: one family (Inter/Geist/SF-like), 2 weights; headlines 96–160 px, body/supers 40–56 px, captions 44–52 px on 1080p; max ~6 words per kinetic line; high contrast.
5. Safe areas: keep text inside 90% title-safe (~96 px side margins, 54 px top/bottom; use 120 px for comfort); captions bottom-center above 8% margin, max 2 lines, ~42 chars/line.
6. Color: brand primary + 1 accent + neutrals; green only for success/payment confirmation; dark or soft-gradient backgrounds so phone screens pop; consistent across scenes.
7. Device mockups: real recordings inside a clean phone frame (rounded 48–60 px corners, soft shadow), slight 3D tilt/parallax, scale 0.95->1 on entrance; never stretch recordings; crop status bar or fake a clean one (9:41, full battery).
8. Guide the eye: cursor/tap ripples, 1.3–2x zoom-ins on the tapped element (ease-in-out 600 ms), dim/blur the rest; one focal point per shot.
9. Sound mapped to motion: whoosh on transitions (start 50–100 ms before the cut), click/tap on touches, pop on element appears, chime exactly on "Pagado" frame; music ducked -8..-12 dB under VO; music swell/stop at the hook and at the close; final mix -14 LUFS, -1 dBTP.
10. Proof over claims: show real numbers counting up (tabular-nums), real CoDi QR flow end-to-end in one continuous take, end card with name, URL/QR, team, 3 s hold. Spanish subtitles always on (many judges watch muted).
Sources: https://devpost.com/software/xrdc , https://intercom.help/builderbase/en/articles/14836128-builder-s-guide-ch-14-crafting-a-demo-that-lands , https://www.revenuecat.com/blog/engineering/how-to-win-shipaton-part-4-pitching-your-app , https://aitinkerers.org/docs/public/video_production_guide.md?markdown=1 (rules 3–8 are standard motion-design practice, not single-sourced).

## 5. Burned-in subtitles without drawtext

- Current Homebrew `ffmpeg` lacks `subtitles`/`ass` (needs libass) and `drawtext` (needs freetype) — verified locally.
- Option 1 (recommended): render captions in the HTML/Remotion layer (exact fonts, animations, no libass).
- Option 2: `brew install ffmpeg-full` (keg-only, depends on libass, freetype, harfbuzz, fontconfig; created Jan 2026 when core `ffmpeg` was slimmed, Homebrew/homebrew-core PR #261303). Use full path: `/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg -i in.mp4 -vf "subtitles=subs.srt:force_style='FontName=Inter,FontSize=22,PrimaryColour=&H00FFFFFF,OutlineColour=&H80000000,BorderStyle=3,MarginV=60'" -c:a copy out.mp4`. Verify: `.../ffmpeg -filters | grep -E 'subtitles|drawtext'`.
- Option 3: third-party tap `brew install homebrew-ffmpeg/ffmpeg/ffmpeg` (includes freetype/libass by default; conflicts with core ffmpeg — must uninstall it first). Less attractive than ffmpeg-full.
- Option 4: render caption PNG overlays with Pillow/Playwright and `overlay=enable='between(t,a,b)'`.
- Also upload the .srt as a YouTube caption track (soft subs) in addition to burned-in.
Sources: https://formulae.brew.sh/formula/ffmpeg-full , https://github.com/Homebrew/homebrew-core/pull/261303 , https://github.com/homebrew-ffmpeg/homebrew-ffmpeg
