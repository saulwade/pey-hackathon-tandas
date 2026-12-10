<!-- NOTA PARA SAUL (no se pega; count_words.py no cuenta comentarios HTML):
Los [CONFIRMAR] que quedan dependen de la tanda real con 3 celulares del jueves (ID, ligas, tiempos, banco del push)
o de datos tuyos (video, repo, correo). Si algo no llegó a funcionar en real, muévelo a "Limitaciones conocidas".
"Pagar desde este cel", WhatsApp y Shopify se describen como funcionalidad: confírmalos antes de enviar.
Límite: 1000 palabras. -->

# Instrucciones de prueba · Tanda Clara

## 1. Ligas

- **Demo público:** https://d2zs3p9aqz129r.cloudfront.net
- **Video (≤ 3 min):** [CONFIRMAR TRAS GRABACIÓN DEL JUEVES: URL DEL VIDEO EN YOUTUBE, NO LISTADO]
- **Código:** https://github.com/saulwade/pey-hackathon-tandas
- **Pitch deck:** `submission/deck/index.html` en el repositorio (también en `.pptx`).

Funciona en el navegador del celular o de la computadora; no hay que instalar nada ni crear cuenta.

## 2. Tanda de ejemplo

Dejamos una tanda real para que la revisen sin crear una nueva:

- **Liga al libro público:** [CONFIRMAR TRAS PRUEBA DEL JUEVES: https://d2zs3p9aqz129r.cloudfront.net/#/t/<ID>]
- 3 integrantes del equipo, cuota de **$1.00 MXN**.
- **Modo directo**: cada cuota liquida en la CLABE de quien recibe esa ronda. Tanda Clara nunca recibe ni guarda dinero.

En el libro público verán las rondas, a quién le toca recibir, quién ya pagó y la clave de rastreo de cada pago. Solo se muestran nombres abreviados; nunca teléfonos ni CLABEs.

## 3. Crear su propia tanda (sin pagar)

1. En el demo toquen **"Crear tanda"**: nombre, cuota, frecuencia y número de lugares (mínimo 3).
2. Copien la liga de invitación (o compártanla por WhatsApp) y ábranla en otro navegador o en ventana privada para **unirse** como otro integrante: nombre, celular y CLABE, con casilla de consentimiento.
3. Con los lugares llenos, quien organiza toca **"Iniciar"**: los lugares quedan fijos y se abre la ronda 1.

El monto máximo por cobro del demo está limitado a $1.00 MXN.

## 4. Pagar una cuota (cobro CoDi real)

Pey no tiene ambiente de pruebas: **cualquier pago es real** y no se devuelve. Es opcional; el video muestra el flujo completo. El cobro solo puede llegar a una CLABE que ya esté activa en Pey, por eso para pagar recomendamos la tanda de ejemplo.

1. Abran la liga de integrante de prueba: [CONFIRMAR TRAS PRUEBA DEL JUEVES: LIGA DE INTEGRANTE PARA JUECES].
2. Toquen **"Pagar mi cuota"**. Hay dos formas:
   - **"Pagar desde este cel"**: Tanda Clara pide a Pey un **cobro CoDi push** al celular registrado; la notificación llega a la app bancaria y solo hay que aceptar. Sirve cuando el QR está en el mismo teléfono.
   - **QR CoDi**: la app pide a Pey un QR por el monto exacto, con vigencia de 1 hora; se escanea desde la app del banco en otro teléfono.
3. Regresen al libro; no hace falta recargar.

Si prefieren no pagar, revisen los pagos ya registrados en la tanda de ejemplo y el video.

## 5. Qué debe verse

- En segundos, la fila de la cuota cambia a **pagada** (verde) con la **clave de rastreo**. [CONFIRMAR TRAS PRUEBA DEL JUEVES: tiempo típico observado].
- Cuando todas las cuotas de la ronda están pagadas, la ronda pasa a **fondeada**.
- Quien recibe toca **"Recibí"**; la ronda se cierra y se abre la siguiente.
- La sección **Actividad** registra cada paso (pago recibido, ronda fondeada, confirmación).
- El botón **"¿Quién falta?"** arma un mensaje de WhatsApp con quién no ha pagado (sin teléfonos ni montos de nadie más).

Por dentro, al llegar el webhook de Pey el sistema:

1. Verifica la firma Standard Webhooks sobre el **cuerpo crudo** y la ventana de tiempo.
2. Ubica la cuota por el QR o cobro que la generó.
3. **Confirma con `GET /transaction/{id}`**: estado PAID, monto exacto y `payableId` igual al id de ese QR.
4. Aplica la transición de forma **idempotente**: el mismo webhook o `transactionId` no acredita dos veces; un monto distinto queda como `mismatch`.
5. Si el webhook se pierde, la **conciliación** programada consulta las transacciones del QR y acredita el pago.

Esto ya se verificó contra Pey real: un QR de $0.01 pagado desde una app bancaria, webhook firmado verificado en AWS y `GET /transaction` = PAID.

Si una cuota está vencida o por vencer, una tarea programada envía un **push CoDi** de recordatorio (máximo uno cada 24 h). [CONFIRMAR TRAS PRUEBA DEL JUEVES: banco(s) donde llegó el push].

## 6. Bounties (WordPress y Shopify)

Mismo stack (AWS CDK, Lambda en Python, API Gateway, DynamoDB) con un módulo de **órdenes** (`/orders`): QR CoDi por pedido, webhook firmado, `GET /transaction`, expiración y conciliación.

- **WordPress / WooCommerce**: plugin en `code/bounty-woocommerce/` (zip instalable). Al pagar el pedido aparece el QR CoDi y el pedido pasa a pagado al confirmarse el cobro.
- **Shopify**: app que muestra el QR CoDi en la página de gracias y marca el pedido como pagado (pedido real de $0.10 pagado el 9 dic). La extensión se publica con Shopify CLI; el backend, con CDK.
- Entregable de cada bounty: el plugin y la app, respectivamente. El backend compartido se ofrece con licencia de uso, no se cede dos veces.

## 7. Cómo correr las pruebas

Requisitos: Python 3.11 o superior. No se necesitan credenciales de Pey ni de AWS: las pruebas usan memoria y DynamoDB simulado (moto).

```bash
cd code/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

Resultado esperado: **620 passed**. Cubren validación de CLABE, firma de webhooks (cuerpo alterado, timestamp vencido), idempotencia, montos distintos, confirmación con la API, conciliación, recordatorios, handlers HTTP y más de 100 casos adversarios (carreras, pagos duplicados o vencidos, Unicode, firmas).

Infraestructura (opcional, sin desplegar): `cd code/backend/infra && cdk synth` genera la plantilla (API Gateway, Lambdas, DynamoDB, Secrets Manager, CloudFront, WAF y la regla programada) sin cuenta AWS.

## 8. Limitaciones conocidas

- **Pago real obligatorio**: Pey no tiene sandbox; usamos montos de $0.01 a $1.00.
- **Activación de CLABEs**: registrar una CLABE en Pey puede tardar hasta 5 días hábiles; una tanda nueva solo cobra cuando las CLABEs de quienes reciben están activas.
- **Push CoDi**: algunos bancos no muestran la notificación; el QR siempre funciona como alternativa.
- **Autenticación sencilla**: cada integrante entra con una liga con token firmado (HMAC); quien organiza puede reenviar el acceso. En producción haría falta OTP.
- **Cumplimiento**: Tanda Clara solo hace dispersión directa (nunca concentra ni custodia pagos de terceros); el equipo legal de Pey confirmó por escrito (7 dic 2026) que el esquema es válido y no constituye captación ni financiamiento colectivo.

## 9. Contacto

Si algo no carga, escríbannos al correo registrado en el portal o abran un issue en https://github.com/saulwade/pey-hackathon-tandas/issues.
