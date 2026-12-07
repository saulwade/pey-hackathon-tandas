#!/usr/bin/env python3
"""Renderiza scenes.html a MP4 (1920x1080, 30 fps) con Playwright + ffmpeg. Determinista: cada frame = setT(t).
  pip install playwright && playwright install chromium     (ffmpeg debe estar en el PATH)
  python3 render.py [--fps 30] [--scale 1.0] [--out tanda_motion.mp4] [--max-seconds N]"""
import argparse, pathlib, subprocess, tempfile
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser()
ap.add_argument("--fps", type=int, default=30); ap.add_argument("--scale", type=float, default=1.0)
ap.add_argument("--out", default="tanda_motion.mp4"); ap.add_argument("--max-seconds", type=float)
a = ap.parse_args()
html = pathlib.Path(__file__).with_name("scenes.html").resolve().as_uri()
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=a.scale)
    pg.goto(html); dur = pg.evaluate("DUR"); dur = min(dur, a.max_seconds) if a.max_seconds else dur
    n = int(dur * a.fps)
    for i in range(n):
        pg.evaluate(f"setT({i / a.fps})"); pg.screenshot(path=f"{tmp}/f{i:05d}.png")
        if i % 100 == 0: print(f"{i}/{n}", flush=True)
    b.close()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps), "-i", f"{tmp}/f%05d.png", "-vf", "scale=1920:1080",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "veryfast", a.out], check=True)
print("listo:", a.out)
