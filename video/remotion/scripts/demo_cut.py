"""Corte de la demo orgánica: rangos por clip, quita pausas largas (timestamps de palabras),
difumina tramos con datos privados y genera public/demo/cut.mp4 + src/demoCaptions.json."""
import json, subprocess, sys, re
S = sys.argv[1]            # carpeta con transcript.json
D = '/Users/saulwadesilva/tanda-video/public/demo'
tr = json.load(open(f'{S}/transcript.json'))
FPS = 30
SPEED = 1.12
# (clip, inicio, fin, [(blur_ini, blur_fin)...]) en segundos del clip
PLAN = [
  ('IMG_3145', 0.55, 12.95, []),
  ('IMG_3146', 0.00, 7.85, []),
  ('IMG_3147', 0.45, 13.45, []),
  ('IMG_3148', 0.00, 19.20, [(13.6, 19.3)]),
  ('IMG_3148', 29.9, 48.40, [(29.9, 30.8), (34.3, 37.2)]),
  ('IMG_3151', 0.40, 17.20, []),
  ('IMG_3151', 18.8, 24.50, [(20.3, 26.4)]),
  ('IMG_3151', 26.3, 29.20, []),
  ('IMG_3152', 0.90, 22.40, []),
]
FIX = {'kodi': 'CoDi', 'kodi.': 'CoDi.', 'fundida.': 'fondeada.', 'whatsapp': 'WhatsApp', 'qr': 'QR',
       'clave': 'CLABE', '7.13': '7:13', 'pm': 'p.m.'}
def words(clip):
    out = []
    for s in tr[f'{clip}.wav']:
        for w in s.get('words', []):
            out.append((w['start'], w['end'], w['word'].strip()))
    return out
pieces, caps, t = [], [], 0.0
GAP, KEEP = 0.55, 0.22
for clip, a, b, blurs in PLAN:
    ws = [w for w in words(clip) if w[0] >= a - 0.05 and w[1] <= b + 0.3]
    # sub-rangos: corta pausas internas > GAP
    subs, cur = [], [a, None]
    for i in range(1, len(ws)):
        gap = ws[i][0] - ws[i-1][1]
        if gap > GAP:
            cur[1] = ws[i-1][1] + KEEP; subs.append(cur); cur = [ws[i][0] - KEEP * 0.6, None]
    cur[1] = b; subs.append(cur)
    for sa, sb in subs:
        sa, sb = max(a, sa), min(b, sb)
        if sb - sa < 0.3: continue
        # partir por tramos de blur
        cuts = sorted({sa, sb, *[x for bl in blurs for x in bl if sa < x < sb]})
        for x0, x1 in zip(cuts, cuts[1:]):
            bl = any(b0 <= x0 + 1e-6 and x1 <= b1 + 1e-6 for b0, b1 in blurs)
            pieces.append((clip, x0, x1, bl, t))
            for w0, w1, wt in ws:
                if x0 - 0.05 <= w0 < x1:
                    caps.append({'t': round(t + (w0 - x0), 3), 'e': round(t + (min(w1, x1) - x0), 3), 'w': wt})
            t += x1 - x0
for c in caps:
    c['w'] = FIX.get(c['w'].lower(), c['w'])
    c['t'] /= SPEED; c['e'] /= SPEED
# muletillas / tropiezos
ws_ = [c['w'].lower().strip('.,') for c in caps]
drop = set()
for i, w in enumerate(ws_):
    nxt = ws_[i+1] if i + 1 < len(ws_) else ''
    prv = ws_[i-1] if i else ''
    if w == 'este' and nxt == 'aquí': drop.add(i)
    if w == 'pues': drop.add(i)
    if w == 'también' and prv == 'una': drop.add(i)
    if w == 'gracias': drop.add(i)
    if w == 'le' and ws_[i+1:i+4] == ['voy', 'a', 'vamos']: drop |= {i, i+1, i+2}
    if w == '7' and nxt == '13': caps[i]['w'] = '7:13'; drop.add(i+1)
caps = [c for i, c in enumerate(caps) if i not in drop]
# frases de subtítulo: corta en puntuación o ~38 caracteres
lines, cur = [], []
for c in caps:
    cur.append(c)
    txt = ' '.join(x['w'] for x in cur)
    if re.search(r'[.?!]$', c['w']) or (c['w'].endswith(',') and len(txt) > 14) or len(txt) > 40:
        lines.append(cur); cur = []
if cur: lines.append(cur)
cues = []
for ln in lines:
    txt = ' '.join(x['w'] for x in ln).strip()
    cues.append({'from': round(ln[0]['t'] * FPS), 'to': round(ln[-1]['e'] * FPS) + 6, 'text': txt.rstrip(',')})
prev_end = True
for c in cues:
    if prev_end: c['text'] = c['text'][0].upper() + c['text'][1:]
    prev_end = bool(re.search(r'[.?!]$', c['text']))
for i in range(len(cues) - 1):
    cues[i]['to'] = min(cues[i]['to'], cues[i+1]['from'])
json.dump({'durationInFrames': round(t / SPEED * FPS), 'cues': cues,
           'pieces': [{'clip': p[0], 'a': p[1], 'b': p[2], 'blur': p[3], 'at': p[4] / SPEED} for p in pieces]},
          open('/Users/saulwadesilva/tanda-video/src/demoCaptions.json', 'w'), ensure_ascii=False, indent=1)
# ffmpeg
inputs, fc, n = [], [], 0
srcs = sorted({p[0] for p in pieces})
for s in srcs: inputs += ['-i', f'{D}/{s}.mp4']
for i, (clip, a, b, bl, _) in enumerate(pieces):
    k = srcs.index(clip)
    v = f'[{k}:v]trim={a:.3f}:{b:.3f},setpts=PTS-STARTPTS,fps={FPS}'
    if bl: v += ',gblur=sigma=45,eq=brightness=-0.12'
    fc.append(v + f'[v{i}]')
    fc.append(f'[{k}:a]atrim={a:.3f}:{b:.3f},asetpts=PTS-STARTPTS,afade=t=in:d=0.03,afade=t=out:st={max(0,b-a-0.04):.3f}:d=0.04[a{i}]')
fc.append(''.join(f'[v{i}][a{i}]' for i in range(len(pieces))) + f'concat=n={len(pieces)}:v=1:a=1[vc][ac]')
fc.append(f'[vc]setpts=PTS/{SPEED}[vo]')
fc.append(f'[ac]atempo={SPEED}[ao0]')
fc.append('[ao0]highpass=f=90,afftdn=nf=-28,acompressor=threshold=-20dB:ratio=3:attack=5:release=120,loudnorm=I=-16:TP=-1.5:LRA=9[ao]')
cmd = ['ffmpeg', '-v', 'error', '-y', *inputs, '-filter_complex', ';'.join(fc), '-map', '[vo]', '-map', '[ao]',
       '-c:v', 'libx264', '-preset', 'medium', '-crf', '18', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', f'{D}/cut.mp4']
subprocess.run(cmd, check=True)
print(f'duración {t/SPEED:.1f}s, piezas {len(pieces)}, cues {len(cues)}')
for c in cues: print(f"{c['from']/FPS:6.1f} {c['text']}")
