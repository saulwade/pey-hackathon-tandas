# Lista de tomas · grabación del jueves 10 dic (noche) · respaldo: viernes 11 temprano

Objetivo: el material real de **0:26–2:14** y **2:36–2:56** del guion (`guion-voz.md`). El motion ya está hecho; esto es lo que **prueba** el cobro CoDi de punta a punta. No grabes nada nuevo el sábado.

**Modo único: directo.** Las cuotas liquidan en la CLABE de quien recibe la ronda 1 (Saul). No hay plan B con cuenta del equipo: si algo falla, se repite la toma.

## Antes de grabar (checklist de preparación)

- [ ] Código congelado y desplegado; `pytest -q` en verde.
- [ ] CLABEs de los 3 integrantes registradas en Pey y en estado `ACTIVE` (al menos la de quien recibe la ronda 1).
- [ ] "Pagar desde este cel" (push CoDi), "¿Quién falta?" (WhatsApp) y la app de Shopify funcionando en el demo desplegado.
- [ ] Tope por cobro bajo (`PEY_MAX_AMOUNT_MXN=1`) mientras se graba; cuota **$1.00**.
- [ ] 3 celulares al 100 %, modo No molestar, notificaciones de otras apps desactivadas **salvo la app del banco** (el push debe verse).
- [ ] Grabación de pantalla nativa en los 3 celulares + una cámara (o un 4.º celular) por encima del hombro para las tomas donde se ven dos pantallas a la vez.
- [ ] Reloj visible en alguna toma (hora del sistema) para que se note que es en vivo.

## Tomas

| # | Tiempo en video | Qué se graba | Dispositivo | Duración a grabar | Quién |
|---|---|---|---|---|---|
| T1 | 0:26–0:42 | Crear tanda (nombre, cuota $1, frecuencia, 3 lugares) → compartir liga por WhatsApp | Cel 1 (pantalla) | 40 s | Saul |
| T2 | 0:42–0:56 | Abrir la liga → unirse: nombre, celular, CLABE (tapada), casilla de consentimiento. Luego Cel 1: "Iniciar tanda" | Cel 2 + Cel 1 | 40 s | [INTEGRANTE 2: "Ana"] + Saul |
| T3 | 0:56–1:14 | "Pagar mi cuota" → **"Pagar desde este cel"** → llega la notificación de cobro CoDi a la app bancaria → abrir → ver monto → aceptar | Cel 2 (pantalla) + toma por encima del hombro | 60 s (3 intentos) | Ana |
| T4 | 1:14–1:30 | "Pagar mi cuota" → QR en pantalla → escanearlo con la app del banco desde **otro** teléfono → confirmar | Cel 3 (muestra QR) + teléfono que escanea; toma por encima del hombro con ambos | 60 s (3 intentos) | [INTEGRANTE 3: "Beto"] |
| T5 | 1:30–1:56 | Libro en Cel 1 **sin cortar** desde que se acepta el pago: la fila se pone verde sola con clave de rastreo; ronda "fondeada" al pagar ambos. Anota los segundos reales | Cel 1 (pantalla) | Hasta que cambie | Saul |
| T5b | Inserto 1:30–1:56 | Comprobante del banco con la misma clave de rastreo (opcional, muy convincente) | Cel 2 o 3 | 10 s | Ana / Beto |
| T6 | 1:56–2:14 | App del banco de Saul: llegaron los pagos (saldo tapado) → "Recibí" → se abre la ronda 2 → "¿Quién falta?" abre WhatsApp con el mensaje | Cel 1 | 40 s | Saul |
| T7a | 2:36–2:46 | WooCommerce: pagar un pedido → página de pago con QR CoDi → pedido "pagado" (pantalla de pedido recibido o admin) | Laptop | 30 s | Saul |
| T7b | 2:46–2:56 | Shopify: página de gracias con QR CoDi → pagar → pedido marcado como pagado en el admin | Laptop + celular | 30 s | Saul |
| T8 | Respaldo | Terminal con `pytest -q` (447 passed) y `cdk synth` para un inserto de 3 s en 2:14–2:26 | Laptop | 15 s | Saul |
| T9 | Respaldo | Logs del webhook en AWS o panel de Pey con el webhook entregado (200), **solo si no muestra llaves ni secretos** | Laptop | 10 s | Saul |

Para T3/T4 graba **las 3 tomas completas** y elige la mejor. Si el webhook tarda, no lo cortes en grabación; acelera en edición y pon "acelerado" en pantalla.

## Checklist de privacidad (revisar cada toma antes de exportar)

- [ ] **Saldo** de la app bancaria: tapado (desenfoque o recuadro) en todos los cuadros donde aparezca.
- [ ] **CLABE**, número de cuenta o tarjeta: tapados, incluso parciales (también en el formulario de unirse).
- [ ] **Teléfono**: tapado (en el formulario, en la app del banco, en el push, en WhatsApp y en la barra de notificaciones).
- [ ] Nombre completo de titulares en el comprobante y en el push: dejar solo nombre de pila o tapar.
- [ ] Sin `PEY_API_KEY`, `whsec_`, `APP_SECRET`, tokens de integrante ni URLs con token en la barra de direcciones.
- [ ] Sin correos, chats ni notificaciones personales en pantalla (en WhatsApp, usa un chat de grupo creado solo para la prueba).
- [ ] El libro público solo muestra nombres abreviados (p. ej. "Ana G.") y claves de rastreo.
- [ ] Revisa cuadro por cuadro los 2 s antes y después de cada corte (ahí se cuelan las notificaciones).

## Después de grabar

- [ ] Copia los archivos a una carpeta fuera del repo (no subas video crudo a git).
- [ ] Anota en `guion-voz.md` lo que realmente pasó: segundos hasta el verde, banco(s) donde llegó el push.
- [ ] Reemplaza los `[CONFIRMAR TRAS PRUEBA DEL JUEVES]` en `submission/` con esos datos.
- [ ] Edición: motion (escenas 1–3) + T1–T6 + motion (escenas 4–6) + T7, voz en off, `subtitulos.srt`. Exporta 1080p H.264, **≤ 3:00**.
- [ ] Sube a YouTube como **no listado** y verifica que abre en ventana privada.
