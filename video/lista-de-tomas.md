# Lista de tomas · grabación del jueves 10 dic (noche) · respaldo: viernes 11 temprano

Objetivo: tener el material real de **0:30–2:15** del guion (`guion-voz.md`). El motion ya está hecho; esto es lo que **prueba** el cobro CoDi. No grabes nada nuevo el sábado.

## Antes de grabar (checklist de preparación)

- [ ] Código congelado y desplegado; `pytest -q` en verde.
- [ ] Tanda de ejemplo creada en el demo público: 3 integrantes del equipo, cuota **$1.00**, ronda 1 abierta, nadie ha pagado.
- [ ] Modo decidido: `direct` (CLABE de la receptora `ACTIVE`) o `collector`. Anótalo para el guion.
- [ ] `PEY_MAX_AMOUNT_MXN` bajo (1) mientras se graba.
- [ ] Laptop y celulares al 100 %, modo No molestar, notificaciones de otras apps desactivadas.
- [ ] Navegador en ventana limpia (sin marcadores, pestañas ni extensiones visibles), zoom 125 % para que se lea.
- [ ] OBS: 1920×1080, 30 fps. Celular: grabación de pantalla nativa (o QuickTime por cable en iPhone).
- [ ] Reloj visible en alguna toma (hora del sistema) para que se note que es en vivo.

## Tomas

| # | Tiempo en video | Qué se graba | Dispositivo | Duración a grabar | Quién |
|---|---|---|---|---|---|
| T1 | 0:30–0:50 | Abrir la liga del libro público; recorrer rondas, receptora de la ronda 1, filas pendientes | Laptop (OBS) | 40 s | Saul |
| T2 | 0:50–1:00 | Vista de integrante pagador: tocar "Pagar mi cuota"; aparece el QR con monto $1.00 | Laptop (OBS) | 20 s | Saul |
| T3 | 1:00–1:15 | Abrir app bancaria → CoDi / pagar con QR → escanear el QR de la laptop → ver monto → confirmar | Celular del pagador (grabación de pantalla) + toma con otro celular por encima del hombro mostrando laptop y celular juntos | 60 s (3 intentos de pago = 3 tomas) | [INTEGRANTE 2] paga; Saul graba |
| T4 | 1:15–1:50 | Libro en la laptop: la fila cambia a verde sola con clave de rastreo; la ronda pasa a "fondeada" cuando pagan todos | Laptop (OBS), sin cortar desde T3 | Hasta que cambie (anota los segundos reales) | Saul |
| T5 | 1:15–1:50 (inserto) | Comprobante del banco del pagador con la misma clave de rastreo (opcional, muy convincente) | Celular del pagador | 10 s | [INTEGRANTE 2] |
| T6 | 1:50–2:05 | Vista de la receptora: tocar "Recibí"; se cierra la ronda 1 y se abre la 2 | Laptop o celular de la receptora | 20 s | [INTEGRANTE 3] |
| T7 | 2:05–2:15 | Notificación push CoDi de recordatorio llegando al celular (dispara la tarea programada o espera a que corra) | Celular del integrante atrasado | 20 s | [INTEGRANTE] |
| T8 | Respaldo | Terminal con `pytest -q` en verde y `cdk synth` (por si quieres un inserto de 3 s en la parte de robustez) | Laptop | 15 s | Saul |
| T9 | Respaldo | Panel de Pey mostrando el webhook entregado (200) **solo si no muestra llaves ni secretos** | Laptop | 10 s | Saul |

Para T3/T4 graba **las 3 tomas completas** y elige la mejor. Si el webhook tarda, no lo cortes en grabación; acelera en edición y pon "acelerado" en pantalla.

## Checklist de privacidad (revisar cada toma antes de exportar)

- [ ] **Saldo** de la app bancaria: tapado (desenfoque o recuadro) en todos los cuadros donde aparezca.
- [ ] **CLABE**, número de cuenta o tarjeta: tapados, incluso parciales.
- [ ] **Teléfono**: tapado (en la app del banco, en el push y en la barra de notificaciones).
- [ ] Nombre completo de titulares en el comprobante: dejar solo nombre de pila o tapar.
- [ ] Sin `PEY_API_KEY`, `whsec_`, `APP_SECRET`, tokens de integrante ni URLs con token en la barra de direcciones (recorta o tapa la barra si la liga de integrante lleva token).
- [ ] Sin correos, chats ni notificaciones personales en pantalla.
- [ ] El libro público solo muestra nombres abreviados (p. ej. "Saul M.") y claves de rastreo.
- [ ] Revisa cuadro por cuadro los 2 s antes y después de cada corte (ahí se cuelan las notificaciones).

## Después de grabar

- [ ] Copia los archivos a una carpeta fuera del repo (no subas video crudo a git).
- [ ] Anota en `guion-voz.md` lo que realmente pasó: modo, segundos hasta el verde, banco donde llegó el push.
- [ ] Reemplaza los `[CONFIRMAR TRAS PRUEBA REAL]` en `submission/` con esos datos.
- [ ] Edición: motion (escenas 1–3) + T1–T7 + motion (escenas 4–6), voz en off, `subtitulos.srt`. Exporta 1080p H.264, ≤ 3:00.
- [ ] Sube a YouTube como **no listado** y verifica que abre en ventana privada.
