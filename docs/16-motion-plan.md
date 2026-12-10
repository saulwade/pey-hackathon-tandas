# 16 · Plan del motion graphics (video del demo) — 10 dic 2026

Fuente: 5 videos de referencia vistos completos (notas en `video/referencias/`) + investigación web (`video/referencias/research_motion_audio.md`). Los MP4 de referencia NO se suben al repo (son de terceros).

## Qué aprendimos de las referencias
| Video | Lo que tomamos |
|---|---|
| Mauro Arredondo | Claude Code + **Remotion** + skills oficiales. Prompt en 6 bloques (marca → reglas → proyecto → línea de tiempo por segundos → placas fijas primero con `renderStill` → audio → render verificado con ffprobe). Música y SFX **generados por código** (sin licencias). Crítica principal: 2 s por placa es muy rápido para leer. |
| Viegas Estudio | Motor HTML con `seek(t)` + Playwright + ffmpeg (igual que nuestro `render.py`). 5 claves: una idea por pantalla, ≤2 fuentes, 3 colores HEX, entrar rápido/frenar lento con escalonado de ~0.08 s, salida al 70 % de la entrada. SFX desde un `sfx.json` con tiempos. Prueba de estilo corta antes del render completo. |
| Higgsfield | Brief por secciones (STYLE / COLOURS / MOTION / GRAPHICS / SOUND / CHECK). Primero imagen, después sonido. Un trabajo por prompt. Claude se autoverifica con hojas de contacto; el movimiento y el audio los revisa una persona. SFX alineados a ±1 frame. |
| TomsProject | Remotion: fondo fijo fuera del `TransitionSeries`, escenas transparentes y `slide` de 12 frames, así parece un paneo de cámara continuo. `Easing.out(poly(4))` / `springTiming({damping:200})`. Verificar el motion blur renderizando (Claude dijo que funcionaba y no). |
| Supademo | Un solo "momento aha" en ≤30 s. Textos en pantalla de ≤10 palabras. Voz más conversacional que el texto. Mockups flotantes sobre degradado, cursor, cifras grandes. |

## Decisión: Remotion (plan B: nuestro `render.py` + ffmpeg)
- Remotion es gratis para equipos de ≤3 personas. Inserta las grabaciones reales de los celulares exactas por frame, coloca SFX/música/voz por frame (`<Sequence>` + `<Audio>`), trae transiciones y subtítulos desde SRT dibujados en React (nuestro ffmpeg no tiene `drawtext` ni `libass`).
- **El proyecto vive fuera de OneDrive** (`~/tanda-video`): `node_modules` se rompe en carpetas sincronizadas. Al final se copian a `video/remotion/` solo las fuentes (sin `node_modules` ni renders).
- Setup: `npx create-video@latest tanda-video` → `npx remotion add @remotion/media @remotion/transitions @remotion/captions` → `npx skills add remotion-dev/skills` → `npx remotion studio`.

## Marca (de `code/web/styles.css`)
Fondo crema `#FBF6EE` · tinta `#1E1B18` · principal guinda `#B0174F` · acento jade `#0B7257` (**solo** pagos exitosos) · oro `#6F5400` para "ronda completa". Tipografía: SF Pro Rounded (titulares, 850) + system-ui (texto). Ondas guinda del encabezado de la app como motivo.

## Estructura (objetivo 2:45, máximo 2:55)
| Tiempo | Escena | Contenido |
|---|---|---|
| 0:00–0:06 | Gancho | Resultado primero: QR → "¡Pagado!" → fila verde con clave de rastreo y el contador de la ronda. |
| 0:06–0:30 | Problema | La tanda ya existe; lo que falla es la confianza ("alguien guarda tu dinero"). Dato ENIF verificado, cifra gigante. |
| 0:30–0:50 | Solución | Flujo de nodos: cuota → CoDi → CLABE de quien recibe. "Tanda Clara nunca toca el dinero." |
| 0:50–2:00 | **Prueba real** | Grabación de los 3 celulares en mockups: crear, unirse por WhatsApp, pagar con QR y con "Pagar desde este cel", fila verde en segundos, aviso en los otros celulares, "Recibí". Zoom a la parte importante, ripple en cada toque. Contador en pantalla de los segundos entre pago y fila verde. |
| 2:00–2:25 | Técnica | Libro público sin teléfonos ni CLABEs; webhook firmado, `GET /transaction`, idempotencia, 620 pruebas, AWS CDK. Insignias rápidas. |
| 2:25–2:45 | Bounties + cierre | WooCommerce y Shopify cobrando con CoDi (2 tomas cortas). Tarjeta final de 3 s con URL y logo. |

## Flujo de trabajo
1. Saul graba las tomas reales (lista abajo) y, si quiere, la voz.
2. Claude arma placas fijas por escena (`renderStill`) y las revisa con hojas de contacto. Saul aprueba el estilo con una prueba corta de 10 s.
3. Se anima escena por escena (un trabajo por prompt), con los textos en un archivo de datos para cambiarlos sin tocar la animación.
4. Pasada de audio: SFX generados por código y colocados por evento (whoosh 50–100 ms antes del corte, pop al aparecer, ding en el frame exacto del pago), música bajita con ducking bajo la voz, mezcla a −14 LUFS (loudnorm en 2 pasadas).
5. Subtítulos en español siempre visibles (≤2 líneas, ~42 caracteres).
6. Render H.264 + AAC, verificado con ffprobe. **Saul lo ve con audio** y dice qué segundos rehacer (Claude no oye el audio ni ve el movimiento, solo cuadros).

## Audio y licencias
- **SFX y música:** generados por código (sin riesgo de licencia). Si se usa música descargada: YouTube Audio Library o Mixkit, con `video/CREDITS.txt`. Nada de Freesound CC-BY-NC ni música comercial.
- **Voz:** lo mejor es la de Saul. La voz `say` (Paulina) de macOS solo sirve como guía de tiempos: su licencia no permite publicarla. ElevenLabs gratis prohíbe uso comercial; OpenAI TTS sí se permite pero hay que decir "voz generada con IA".
- Si no hay voz: subtítulos grandes + música + SFX (válido; muchos jueces ven sin sonido).

## Reglas de diseño
1. Gancho en ≤5 s mostrando el resultado. 2. Cortes cada 2–4 s en motion; tomas reales de 4–8 s. 3. Nunca easing lineal: expo-out 250–500 ms, springs para los checks, escalonado 40–80 ms. 4. Una idea por pantalla, ≤6 palabras por línea animada, placas con texto ≥3 s. 5. Zonas seguras ≥100 px. 6. Verde solo para pagos. 7. Marco de teléfono limpio, nunca estirar la grabación. 8. Un punto de atención por toma (zoom 1.3–2×, ripple, resto atenuado). 9. El sonido sigue al movimiento. 10. Pruebas, no afirmaciones: cifras reales y el flujo CoDi en una toma continua.

## Lo que Saul tiene que grabar hoy
- Grabación de pantalla vertical de cada celular (iOS/Android nativo), sin notificaciones, batería llena, hora limpia.
- Tomas: crear tanda · compartir por WhatsApp · unirse (×2) · iniciar · pagar con QR desde otro cel · "Pagar desde este cel" · fila verde y aviso en los otros celulares · "Recibí" · ronda 2.
- En las apps bancarias **tapar CLABE, teléfono, saldo y titular** (Reglas §16), o grabarlas de forma que no salgan.
- Opcional: voz en off leída del guion (`video/guion-voz.md`), celular a 20 cm, cuarto silencioso.
