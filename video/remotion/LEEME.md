# Video en Remotion (copia de las fuentes)

El proyecto vivo está en `~/tanda-video` (fuera de OneDrive: `node_modules` se rompe en carpetas sincronizadas).
Aquí solo se guardan las fuentes. Para trabajar desde cero:

    cp -R video/remotion ~/tanda-video && cd ~/tanda-video && npm install
    python3 scripts/audio.py --seconds 10 --bpm 120   # genera public/sfx y public/music (todo por código)
    npx remotion studio                               # vista previa
    npx remotion render StyleTest out/style-test-raw.mp4 --codec=h264 --crf=18

Luego se normaliza el audio a −14 LUFS con `loudnorm` en dos pasadas (ver docs/16-motion-plan.md).
Plan, decisiones y referencias: `docs/16-motion-plan.md`, `video/referencias/`.

Motion completo (48.6 s):

    python3 scripts/audio.py --seconds 48.6 --bpm 120 --drop 13.6 --out main
    npx remotion render Motion out/motion-raw.mp4 --codec=h264 --crf=18

Motion v2 (52 s, todo en la rejilla de 120 BPM):

    python3 scripts/music_v2.py   # música compuesta con el mismo mapa de compases que src/Main.tsx
    npx remotion render Motion out/motion2-raw.mp4 --codec=h264 --crf=18
