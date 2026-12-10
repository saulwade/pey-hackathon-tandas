# Notas: "Crea MOTION GRAPHICS con Claude (2 skills GRATIS)" de Viegas Estudio (C6KuUhNfZow, 36:40)

Fuentes: el transcript completo reconstruido desde `C6KuUhNfZow.es-orig.vtt` (el .txt tiene huecos), las 22 hojas de contactos y unos 40 frames a resolución completa (`C6K_*.jpg` en esta carpeta).
Desfase de las hojas de contactos: el frame real suele estar unos 0-5 s después del tiempo nominal de la hoja.

## 1. Idea clave y stack (NO es Remotion)
- La premisa es que **cada animación es una página web que se graba fotograma a fotograma**.
- Flujo: Claude Code escribe la escena en HTML/CSS/JS. Un motor expone `window.seek(t)` y pinta el estado exacto de cada instante. Un Chrome sin ventana (headless; en pantalla aparece "Playwright") hace una captura por fotograma (secuencia JPG). FFmpeg une las capturas en un MP4.
- La guía lo resume como render determinista: no se pierden fotogramas, no hay tirones y el HTML queda como plantilla reutilizable.
- En el diagrama "Ciertas herramientas" / "De HTML a MP4" (frames 12 s y 1870 s) aparecen cuatro piezas: Claude Code ("escribe el código"), HTML ("cada animación es una página"), Chrome ("fotografía cada fotograma") y FFmpeg ("lo convierte en vídeo"). El resultado son archivos .mp4.
- El 3D se hace con **three.js**: un importmap apunta a `../motor/vendor/three.module.min.js` y a sus addons.
- Promesa del kit: 30 escenas de ejemplo editables, entrega en 4K60, 2D + 3D con cámara real y 1 MP4 por animación. También dice ofrecer "acabado After Effects": curvas exactas, rebote natural, motion blur y 3D real.
- Dependencias que instala la propia skill: Node (para montar las animaciones), Python 3.11, FFmpeg, Playwright/Chrome y Whisper (transcripción y subtítulos).
  - Además instala un modelo de recorte de fondo de unos 100 MB con licencia GPL-3.0. Probablemente es tipo RobustVideoMatting; no se nombra.
  - Y unas "piezas de sonido" que se instalan con `npm install`.
- Estructura del motor, vista en el código a 1853 s (`C6K_1853code.jpg`):
  - Escenas en `escenas/*.html`, por ejemplo `3d-red-globo.html`, `tarjetas-3d.html` y `3d-mascota-salto.html`.
  - Cada escena carga `../motor/estilo.css`, `../motor/temas/<tema>.css` (p. ej. `noche-azul.css`), `../motor/kit-escenas.js` y `../motor/motor.js`.
  - Cabecera de cada escena: formato `#9x16` (por defecto), `#16x9`, `#1x1` o `#4x5`; opción de fondo transparente; tema. Usa CSS vars como `var(--fuente)`.
- Archivos de proyecto que genera (frame 1175 s):
  - `plan-graficos.md` (luego `plan-graficos-v2.md`), `frases.txt` (transcripción por frases) y `sfx.json` (mapa de efectos de sonido).
  - `build_reel.py` (montaje final) y `portada.png`.
  - También `lista-escalonada-previa.mp4` (la prueba de estilo) y `FINAL - <título>.mp4`.
- Salida real del reel: 1080x1920, 60 fps, 84 s, audio normalizado a **-14 LUFS** (el estándar de Reels y Shorts), 117 MB (v1) y 260 MB (v2).

## 2. Las 2 skills
Se descargan gratis desde Skool (Viegas Academy Free; hay que registrarse) y el grupo de WhatsApp. Llegan como zip:

1. **`editar-reels-claude` (v2)**, archivo `editar-reels-claude-v2.zip`. Es el orquestador de edición de reels. Hace:
   - Cortes y eliminación de silencios: "si te equivocas, repite la frase entera; Claude se queda con el último intento".
   - Transcripción con Whisper, subtítulos y palabras clave.
   - Recorte del sujeto (rotoscopia) para meter elementos detrás y delante de la persona.
   - Motion graphics, música y SFX.
   - Su pipeline tiene 7 tareas visibles: Comprobar equipo y carpeta → Entrevista corta → Preparar y transcribir la toma → Recortar al sujeto → Subtítulos y palabras clave → Plan y motion graphics → Sonido y entrega final.
   - Se invoca como `/editar-reels-claude`. Claude la carga sola al ver un mp4 y una petición de edición.
2. **`motion-graphics-claude`** (nueva), archivo `motion-graphics-claude.zip`. Contiene el motor HTML→MP4, más de 30 escenas de ejemplo, temas/estilos y vendor three.js. Sirve para animaciones 2D/3D sueltas: intros, logos, explicadores.
   - Convive con una versión anterior, `motion-graphics-viegas`.

Según la guía, cuál usar depende del objetivo:
- Solo reels editados → Skill 1.
- Solo animaciones → Skill 2.
- Reels con animaciones profesionales → las dos.

No se muestra el SKILL.md por dentro. Sí se ven sus efectos:
- Hace una entrevista con preguntas de opción múltiple.
- Crea la carpeta "Mi estilo" con logos, tipografías y referencias. Si no hay guía de estilo, copia la de ejemplo de Viegas a `Mi estilo/Reglas-de-estilo.md`.
- Pide aprobación del plan antes de construir.
- Revisa fotogramas sueltos de los momentos clave antes de entregar.

## 3. Instalación (tal cual el vídeo)
1. Hace falta cuenta de Claude con **plan Pro como mínimo** (el gratis no incluye Claude Code), la **app de escritorio** (Win/Mac/Linux) y pasar de modo Chat a **modo Code**. No funciona en móvil ni iPad.
2. Arrastrar los dos .zip al chat de Claude Code y escribir: «Instala estas dos skills y comprueba que mi ordenador tiene todo lo necesario para editar reels y hacer motion graphics».
   - Claude las descomprime en `~/.claude/skills/`.
   - Si ya había una versión anterior, hace backup (`~/.claude/editar-reels-claude-backup-<fecha>`).
3. Claude revisa el equipo e instala lo que falte (ffmpeg, Node, Python, etc.), pidiendo permiso. La primera vez tarda unos 5 minutos.
4. Elegir carpeta de trabajo y confiar en el entorno. Él usa "Omitir permisos" (modo auto) para que no pregunte cada paso.
5. Abrir un chat nuevo para que aparezcan las skills. Comprobar con «¿Qué skills tengo instaladas?».
6. La alternativa manual es copiar las carpetas a la carpeta de skills (las guías traen las rutas para Win/Mac).

## 4. Flujo de trabajo paso a paso (demo real)
1. Adjuntar el vídeo (mp4) y dictar el prompt por nota de voz (micrófono en el chat; si falla, revisar los permisos del micrófono en Ajustes).
   - Prompt v1, parafraseado: editar el vídeo de forma muy visual, con elementos detrás y delante, subtítulos, sin cortar (ya venía cortado), motion graphics de alto nivel y consistencia visual. Incluye para qué y para quién es.
2. **Entrevista** (4 preguntas, frames 862-895 s):
   - (1) Instalar las piezas de sonido (npm) y el modelo de recorte: sí.
   - (2) Calidad de entrega: 1080p recomendado si la toma es 1080. 4K da gráficos más nítidos pero tarda más.
   - (3) Estilo visual: "Estilo Viegas Estudio (recomendado: cristal líquido, rebote suave, tipografía de impacto)", crearlo desde cero (te pregunta colores y tipografía) u otro.
   - (4) Música: Lo-Fi (recomendado: "no compite con tu voz"), Synthwave 80s, sin música (solo voz y efectos) u otro.
3. Transcripción y propuesta de **palabras clave en oro**, más un **plan de motion graphics** guardado en `plan-graficos.md`.
   - Ejemplo de plan: un hilo de "5 claves del prompt" con número gigante 01-05 detrás de la persona, una tarjeta de cristal delante que lo demuestra, una escena a pantalla completa en "movimiento" y un resumen final.
   - Botones: «Sí, constrúyelo» / «Quiero cambiar algo».
   - Aquí puedes nombrar escenas del catálogo: "abanico de pantallas 3D", "túnel de texto 3D", etc.
4. Recorte del sujeto en segundo plano mientras construye los gráficos. Al terminar entrega el MP4 y un resumen de capas: qué va detrás, qué delante, escenas a pantalla completa, subtítulos, música y "32 efectos de sonido sincronizados".
5. **Iteración v2** con un prompt mucho más específico (ver §5):
   - Claude diagnostica el fallo de rotoscopia: la máscara se había guardado a 30 fps con el vídeo a 60, y se desincronizaba. Lo arregla y además **parchea la skill** (usa siempre los fps reales; el montaje se detiene y avisa si máscara y vídeo no coinciden).
   - Rehízo la toma a 60 fps y corrigió palabras de la transcripción.
   - Crea el estilo nuevo y enseña primero una **prueba de estilo** (`lista-escalonada-previa.mp4`) más `plan-graficos-v2.md`. Pide aprobación con las opciones: construir, ajustar estilo, ajustar guion u otro.
   - Construye las escenas 3D leyendo las escenas del kit y adaptándolas a vertical y al guion. Monta, revisa fotogramas sensibles (ve un choque entre tarjetas y subtítulos y lo corrige) y exporta la v2.
6. Si algo no gusta: "dime el segundo y lo rehago solo a él". Para pedir 4K: «monta todas las escenas en 4K y exporta de nuevo».

## 5. Estructura de prompt que funciona (lo central)
"La clave: darle contexto" y "cuanto más específico, menos errores". Explícaselo como a otro editor humano. Estructura del prompt v2 (parafraseada):
1. **Primero los errores**, priorizados: qué falló y que no se repita.
2. **Nombres de animaciones del catálogo** que quieres: movimientos de cámara 3D, logo 3D, tarjetas 3D con contenido del tema, globo 3D con logos conectados, mascota que rebota.
3. **Estilo de fondo y marca** pegando el prompt generado por el configurador de la guía (colores HEX, trama, halo, tipografía, curva).
4. **Animación de texto** pegada del visor. Ejemplo: título palabra a palabra, "caer con rebote", curva salidaQuint, 0,08 s de escalonado, palabra clave en color de acento; sale igual pero al revés y más rápido.
5. **Referencia en vídeo o captura**: Pinterest → descargar (KlickPin) → guardar en `Mi estilo/referencias/` → «recrea estos movimientos en una escena a pantalla completa en el momento oportuno».
   - También una captura de un frame concreto: «una píldora con mano que hace clic y de ahí salen nodos para el guion».
6. **Formato**: «adáptalo a 1080x1920 vertical».
7. Pedir que lo ajuste al guion para que tenga sentido con lo que se dice.
- Truco: Shift+Enter para pegar varios prompts en un solo mensaje.
- Prompt de estilo generado por la guía (ejemplo real, parafraseado):
  - Crea un estilo nuevo en `estilo.json`/`estilo.css` (o como tema `motor/temas/mi-estilo.css`).
  - Fondo `#0D0C0F` con rejilla muy sutil mediana. Halo del acento suave desde abajo; acento `#D97757` para la palabra clave, las píldoras y lo activo. Texto `#F4F2EE`, tarjetas `#18171B` con esquinas de 18 px.
  - Títulos en Bricolage Grotesque. Movimiento "suave premium". Sombras profundas.
  - «Enséñamelo primero con el ejemplo lista-escalonada».
  - API del motor: `escena({ fondo:'marca', trama:{tipo:'rejilla', tamano:77, intensidad:0.25}, halo:0.30, degradado:{tipo:'suave', fuerza:0.35, ciclo:8} })`.

## 6. Catálogo de la guía "Kit Motion Graphics Viegas" (secciones y escenas)
- Secciones: Instalar, El prompt, Qué pedir, Estilos, Tu marca, Tus recursos, Referencias, Jerarquía, Curvas, Aula, Proceso, Criterio, Reels, Formatos.
- Abrir y presentar marca:
  - Logo con barrido y arco (`logo-arco-3d`): intro de 4 s con un arco 3D.
  - Logo 3D (`logo-3d`): extruido, luces de estudio, cámara en órbita, 5 s.
  - Cierre con título (`cierre-titulo`).
  - Logo que se arma en piezas (`3d-asterisco`): 6 s, con bokeh.
  - Mascota que salta y saluda (`3d-mascota-salto`): 7 s, vertical.
  - Titular 3D letra a letra (`3d-titular`).
- Explicar cómo funciona algo: flujo de nodos (4 pasos que se marcan con ✓) y proceso paso a paso con la cámara viajando, sincronizado con la voz (`recursos/voz.srt`).
- Datos y producto: estadística gigante (contador hasta 3,4M, +212 % y gráfica), frase cinética palabra a palabra, túnel de texto, gráficos 3D y producto 3D.
- Cámara y transiciones: transición en prisma (zoom a través con motion blur), globo con logos conectados, abanico de pantallas 3D.
- "La misma animación, ocho estilos": Viegas oscuro, Claro minimal, Editorial, Neón, Pastel, Corporativo, Brutalista y Lujo. Cada uno trae su prompt y los valores para `estilo.json`.
  - Ejemplo Neón: fondo `#07060F`, acentos `#00F0FF`/`#FF2BD6`, Syne, curva "atrás", esquinas de 10 px.
- Configurador "Crea tu estilo y llévate el prompt":
  - Colores de fondo, acento, texto y tarjetas.
  - Esquinas y movimiento.
  - Trama: rejilla o líneas, con tamaño e intensidad.
  - Degradado animado: ninguno, suave o aurora; con fuerza y velocidad.
  - Halo y tipografía.
  - Genera el prompt automáticamente.
- Visores interactivos:
  - Texto: trocear por letras, palabras o líneas. Efectos como "caer con rebote" y "revelado con máscara". Curvas como salidaQuint y entradaCubica. Escalonado de 0,08 s.
  - "Ocho formas de entrar y salir", por ejemplo giro 3D (rotateY), caída (translateY+rotate) y barrido circular (clip-path).
  - Cámara 3D con ejes X/Y/Z y movimientos: estática, dolly, zoom, truck, pedestal, pan, tilt, roll, órbita, grúa, dolly zoom y cámara en mano. Ejemplo de prompt: «dolly in lento de 10 a 7 unidades, con 15° de órbita y cámara en mano muy suave; nunca se para».
- "Primero lo grande, luego el detalle" y "Mide la referencia": analizar la referencia antes de recrearla.

## 7. Reglas de diseño ("criterio visual": las 5 claves que el propio reel enseña)
1. **Jerarquía visual**: una idea por pantalla. Lo demás, pequeño y con aire.
2. **Tipografías**: máximo 2. Una con fuerza para titulares y otra limpia y rápida de leer.
3. **Paleta en código (HEX)**: fondo, color principal y acento. Nada más.
4. **Movimiento**: curvas de velocidad y rebote como un editor profesional. Los elementos **entran rápido y frenan lento**, y todo entra **escalonado**, no de golpe.
   - Regla de oro del kit: lo que entra frena (curva de salida, con rebote si es la marca) y lo que sale acelera (curva de entrada). La salida dura un 70 % de la entrada y es más rápida, al revés que la entrada.
5. **Ritmo y referencia**: decir cada cuánto cambia algo (unos 2-3 s) y enseñar ejemplos (capturas o vídeo para que lo analice frame por frame).

Más técnicas vistas:
- Números gigantes 01-05 detrás de la persona (gracias al recorte).
- Tarjetas de cristal ("liquid glass") delante, a la altura del pecho y sin tapar la cara.
- Palabras clave en dorado o acento con zoom suave.
- Dos tipos de subtítulo: el normal (blanco, animación sutil) y el de palabra clave (más grande, otra animación, a veces detrás del sujeto).
- Escenas a pantalla completa como respiro.
- Fondo oscuro con rejilla sutil y halo cálido abajo.

## 8. Audio
- Música generada por código con un "sintetizador de audio" propio, de un vídeo anterior con Gemini. Estilos lo-fi o synthwave 80s.
- Las piezas de sonido se instalan vía npm. También puedes aportar tu propia música e indicar el volumen.
- SFX sincronizados con los eventos visuales, mapeados en `sfx.json` (32 efectos en la demo).
- Mezcla final normalizada a -14 LUFS.
- **Voz**: es la toma grabada del creador. No hay TTS en este vídeo.

## 9. Modelo, coste y tiempos
- Usa **Opus 5.5**. Recomienda esfuerzo bajo-medio con Pro de 17-20 USD; en Max/Ultra puede subir. El esfuerzo máximo gasta hasta 3,5x más que el medio. Él usa "Alto".
- La construcción v2 tardó más de 12 min solo en leer y adaptar las escenas 3D. El render consume mucho uso: con su plan llegó al 80 % semanal.

## 10. Pitfalls y tips
- Desincronización de la rotoscopia (máscara a 30 fps con vídeo a 60). Hay que forzar los fps reales y verificar.
- La v1 sin contexto da un resultado "decente pero con errores", por ejemplo fallos en los cortes y en el render de separación.
- Los MP4 pesan más de 100 MB y superan el límite de 30 MB de adjuntos; se ven en la app de escritorio o en el explorador.
- El fondo puede verse en baja calidad a 1080. Para un acabado nítido, pedir el montaje en 4K.
- Pedir siempre una prueba de estilo corta antes del render completo, y aprobar el plan antes de construir.
- Poner logos reales, tipografías descargadas y referencias en la carpeta `Mi estilo` (logos/, tipografías/, referencias/). El kit espera el logo en `recursos/logo.svg`.
- Claude revisa fotogramas sueltos, pero no ve el vídeo entero reproducido: hay que mirarlo con sonido e indicar segundos concretos.

## 11. Aplicación a la demo de Tanda Clara (≤3 min, 16:9)
- Replicar el patrón **HTML + `window.seek(t)` + Chrome headless (Playwright) + ffmpeg**: una escena HTML por beat (cada una es un MP4) y luego concatenar con ffmpeg.
- Música generada o libre de derechos, con mezcla a -14 LUFS.
- Definir antes un `estilo` con 3 colores HEX, 2 fuentes, curva de rebote suave, escalonado de 0,06-0,08 s y fondo oscuro con rejilla sutil y halo. Primero una prueba de estilo y después el plan.
- Escenas útiles del catálogo:
  - Estadística gigante (el contador del ahorro de la tanda).
  - Flujo de nodos (organizador → integrantes → QR CoDi → pago confirmado ✓).
  - Abanico de pantallas (capturas de la app).
  - Frase cinética (el gancho).
  - Logo 3D (cierre).
- Voz: grabarla o usar TTS aparte, porque el vídeo no cubre TTS. Pasarla por Whisper para sincronizar los SFX y los cortes con la transcripción.
