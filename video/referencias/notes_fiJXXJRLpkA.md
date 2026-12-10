# Notas: "Cómo usar Claude para hacer Motion Graphics" (Mauro Arredondo, fiJXXJRLpkA, 825 s)

Fuentes revisadas: transcript completo, las 9 contact sheets, frames a resolución completa (fiJ_230, fiJ_400 + recortes fiJ_pA/fiJ_pB, fiJ_402, fiJ_500, fiJ_505, fiJ_565, fiJ_605), y la guía-artifact del autor (claude.ai/artifact/RXeDwahgtw5biiA95ZHBuU, leída read-only).

## 1. Stack
- **Claude Desktop app, pestaña "Code"** (Claude Code en modo Local) con una carpeta de trabajo dedicada (`motion-graphics-ia`, con guiones, sin espacios). La carpeta limita el acceso de Claude.
- **Claude in Chrome** (extensión) para que Claude navegue la web de la marca y extraiga colores/tipos/logos/productos.
- **Node.js (LTS)** + **Remotion** + **skills oficiales de Remotion** (instaladas por Claude con un prompt; se ve el instalador "SKILLS" en terminal ~240 s). Three.js solo si hace falta 3D.
- **Python/Node para audio**: música y SFX **sintetizados por código** (osciladores, ruido filtrado, envolventes) a WAV. En la demo Claude escribió `audio.py` (~750 líneas) y `recortes.py`; también `launch.json` (Remotion Studio en puerto 3032).
- **ffprobe/ffmpeg** para verificar el MP4. Remotion `renderStill` para "placas" PNG.
- Modelo: **Sonnet 5.5, esfuerzo "Extra"** (dice que High o Medium bastan; Opus = más lento, quizá mejor). Sin skills extra propias: advierte que muchas skills/memorias sesgan el estilo y dificultan flujos nuevos.
- After Effects: opcional; se le puede pedir "dame el proyecto After Effects" o un script que corra en AE abierto. Remotion → ProRes 4444 con fondo transparente para lower thirds en Premiere.
- No usa screen recorder ni voz en off (lo menciona como posible video futuro).

## 2. Workflow paso a paso
1. Plan pago ($20 Pro mínimo). Instalar Claude Desktop + Claude in Chrome.
2. Pestaña Code → Local → Open folder → crear `motion-graphics-ia`.
3. **Prompt de setup** (paso 3 de la guía): "Hola Claude, quiero hacer motion graphics con código usando Remotion. Explicame en simple…" + checklist: verificar Node.js, si no instalar LTS, instalar skills oficiales de Remotion en esta carpeta.
4. **Abrir chat nuevo** en la misma carpeta (para que arranque con skills cargadas).
5. **Meta-prompt** (paso 4): no pide el video, pide que Claude ESCRIBA el prompt. Plantilla con huecos `[tema]` y `[web o marca]`: animación de 10 s con Remotion; usar colores, estilo de comunicación, tipografía y logos de la marca; que el prompt ordene investigar (no entrar a la web ahora); crear carpeta nueva del proyecto; que Claude cree música y SFX sin buscar en ningún lado; mostrar cada placa a medida que esté; dejar el MP4 visible en el chat; guardar en `Renders/`; "Solo escribime el prompt. No hagas nada más."
6. Rellena con la URL de la tienda + tema dictado por micrófono. Revisar/pedir formato (salió 1920x1080).
7. Copiar el **super-prompt** resultante → nueva pestaña de Claude Code → enviar → esperar (~25 min, 21% de la sesión de 5 h del plan $20).
8. Ver resultado → **una ronda de correcciones por voz** (Ctrl+D dictado): más tiempo de lectura, quitar contadores "01/03", el final de la música se corta de golpe. Añadir motion blur.
9. Cuando aprueba: "adaptamelo a vertical (9:16) y cuadrado (1:1)". Opcional: proyecto AE.

## 3. Estructura del super-prompt (generado por Claude, legible a ~400 s)
Encabezado: spot animado de 10 s con Remotion para X; "Usá las skills de Remotion que tenés instaladas".
- **PASO 1 — Investigá la web (antes de diseñar nada)**: URL; extraer colores hex exactos **del CSS real, no a ojo**; tipografía (si Google Fonts, cargar con `@remotion/google-fonts`; si propia, bajar el archivo; si no, la más parecida y avisar); logos SVG/PNG transparentes (claro/oscuro); estilo de comunicación (voseo/tuteo, formal/canchero, frases, CTAs); productos reales con nombre exacto y fotos; elegir 3-4. Resumir hallazgos en pocas líneas y seguir.
- **REGLAS**: no inventar nada (productos, precios, descuentos, cuotas, stock, links); frenar y preguntar solo si algo bloquea.
- **PASO 2 — Proyecto**: carpeta `gba-dji-spot/` con proyecto Remotion, `assets/` y `Renders/`; avisar si el disco (exFAT) no deja instalar dependencias.
- **PASO 3 — Formato y estructura**: 1920x1080, 30 fps, 300 frames exactos. Timeline: 0–1.5 s gancho + logo; 1.5–7.5 s 3 productos de ~2 s (nombre, foto, beneficio corto de la web); 7.5–10 s cierre logo + URL + CTA en tono de marca. **Cortes en el beat**. Textos grandes en márgenes seguros. **Spring o easing, nada lineal**, transiciones limpias.
- **PASO 4 — Placas primero**: cada frame clave como PNG con `renderStill`, mostrarlas una por una sin esperar OK; animar solo cuando estén todas.
- **PASO 5 — Audio, lo creás vos**: síntesis en Node/Python a WAV, sin stock/samples/librerías. Música instrumental, moderna, energética, tecnológica, **120 BPM → 10 s = 5 compases exactos**, presencia desde el primer medio segundo, cierre con golpe limpio o fade corto. SFX: whoosh en transiciones, impacto por producto, clicks/pops suaves en textos, riser antes del cierre, sting en logo final, **sincronizados al frame**. Mezcla: la música no tapa los efectos, sin clipping ni silencios raros.
- **PASO 6 — Render y entrega**: MP4 H.264 + AAC, yuv420p, 1920x1080, 30 fps en `Renders/<nombre>.mp4`; verificar con ffprobe duración y pistas de video+audio (resto cortado en pantalla).

## 4. Render / verificación (lo que reportó Claude)
- MP4 H.264 yuv420p 1920x1080 30 fps, 300 frames; AAC estéreo 48 kHz, **−16.2 LUFS, pico −2.3 dBFS**, sin silencios. Audio verificado midiendo (loudness + espectrograma), "no a oído". Revisó cuadros del MP4 buscando textos cortados/imágenes rotas.
- Self-review con placas: detectó que la máscara cortaba el "¿" (bug de unidades `em` en padding) y lo corrigió; achicó anillos que rozaban el contador; dio fondo al contador por legibilidad.
- Audio: música en La menor, un acorde nuevo en cada corte; **ducking** (la música baja en cada golpe).
- Motion blur NO aplicado en la 1ª pasada: los degradados oscuros generaban banding y poco disco. En la 2ª pasada lo pidió explícitamente. Motion blur ralentiza render en máquinas modestas.
- Remotion Studio queda abierto en un puerto para inspeccionar la composición.

## 5. Diseño visible en el resultado (~525–545 s, ~790 s)
- Placas tipo "card" de producto: fondo crema/arena (#f5efe3 aprox) y versión oscura navy para cierre; logo GBA arriba-izquierda; **headline sans bold enorme** (PT Sans 700, la de la web) con subrayado grueso ("¿Creás contenido?"); eyebrow en versalitas espaciadas ("CÁMARA", "MICRÓFONO"); pill negra con variante ("Creator Combo"); tarjeta "QUÉ TE CAMBIA" + beneficio con icono; producto recortado sobre círculo de color; **rayos sunburst** animados detrás del producto; contador "01 / 03" (luego quitado: no aporta); cierre con logo grande + CTA + pill con URL.
- Pacing: 2 s por producto resultó **demasiado rápido para leer** — principal corrección.
- Adaptaciones 9:16 y 1:1 reacomodan layout (no solo crop).
- El propio video de Mauro: tarjetas de texto sobre degradado púrpura, subtítulos-píldora palabra clave, PIP circular de cámara sobre capturas.

## 6. Pitfalls y tips
- Pedir siempre el formato/aspect ratio.
- Más esfuerzo/modelo más grande = más tiempo; Sonnet High suele bastar.
- Pedir guion escena por escena antes de animar (guía, modo A). Usar timestamps en los pedidos ("en el segundo 3…") y nombres técnicos (motion blur, máscara, fast box blur, blur de entrada de texto).
- La música sintetizada es "ok"; para resultado pro, poner tu propio track.
- Saber motion tradicional (máscaras, easing) mejora mucho los pedidos.
- Discos exFAT rompen `node_modules`: trabajar en disco interno.
- Una marca valora mensaje y producto, no el "wow IA".

## 7. Reutilizable para Tanda Clara (demo ≤3 min)
- Copiar la arquitectura del super-prompt: Investigar marca → Reglas (no inventar cifras) → Proyecto → Formato y timeline por segundos con cortes en beat (p.ej. 120 BPM: 1 compás = 2 s) → Placas primero con renderStill → Audio sintetizado con lista de SFX por evento → Render H.264/AAC + verificación ffprobe/LUFS.
- Para 3 min: dividir en escenas/compositions; dar ≥3–4 s por placa con texto; música de fondo propia (o sintetizada) con ducking bajo la voz.
- Voz en off: el video NO lo cubre; habrá que añadir TTS/grabación como WAV y usarla como pista maestra que fija los tiempos de escena.
- Pedir 9:16 y 1:1 al final si se necesitan para redes.
