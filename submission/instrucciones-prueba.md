<!-- NOTA PARA SAUL (no se pega; count_words.py no cuenta comentarios HTML):
Reemplaza cada [PLACEHOLDER] y cada [CONFIRMAR TRAS PRUEBA REAL] con lo que verificaste.
Si algo no llegó a funcionar en real, muévelo a "Limitaciones conocidas" en vez de borrarlo.
Límite: 1000 palabras. -->

# Instrucciones de prueba · Tanda Clara

## 1. Demo público

- **URL del demo:** https://d2zs3p9aqz129r.cloudfront.net
- **Video (≤ 3 min):** [URL DEL VIDEO EN YOUTUBE, NO LISTADO]
- **Código:** [URL DEL REPOSITORIO]

Funciona en el navegador del celular o de la computadora; no hay que instalar nada ni crear cuenta.

## 2. Tanda de ejemplo

Dejamos precargada una tanda para que la puedan revisar sin crear una nueva:

- **Nombre:** [NOMBRE DE LA TANDA DE EJEMPLO]
- **ID:** [ID DE LA TANDA]
- **Liga directa al libro público:** https://d2zs3p9aqz129r.cloudfront.net/#/t/<ID DE LA TANDA DEMO>
- Integrantes: [N] personas del equipo, cuota de **$1.00 MXN**, frecuencia [semanal].
- Modo: [direct: cada cuota liquida a la CLABE de quien recibe / collector: todo a la cuenta del equipo] [CONFIRMAR TRAS PRUEBA REAL].

Al abrir la liga verán el **libro público**: rondas, a quién le toca recibir, quién ya pagó y la clave de rastreo de cada pago. Solo se muestran nombres abreviados; nunca teléfonos ni CLABEs.

## 3. Cómo pagar una cuota de $1 (cobro CoDi real)

Pey no tiene ambiente de pruebas: **este es un pago real de $1.00 MXN** que no se devuelve. Es opcional; el video muestra el mismo flujo completo.

1. Abran la liga de integrante de prueba: [LIGA DE INTEGRANTE DE PRUEBA PARA JUECES] (equivale a "entrar" como un integrante de la tanda de ejemplo).
2. Toquen **"Pagar mi cuota"**. La app pide a Pey un QR CoDi por el monto exacto, con vigencia de 1 hora.
3. Escaneen el QR desde la app de su banco (sección CoDi o "Cobrar/Pagar con QR") y confirmen el pago de $1.00.
4. Regresen a la página del libro; no hace falta recargar a mano.

Si prefieren no pagar, pueden revisar los pagos ya registrados en la tanda de ejemplo y el video.

## 4. Qué debe verse

- En unos segundos, la fila de su cuota cambia a **pagada** (verde) y muestra la **clave de rastreo** de la transferencia. [CONFIRMAR TRAS PRUEBA REAL: tiempo típico observado, p. ej. "menos de N segundos"].
- Cuando todas las cuotas de la ronda están pagadas, la ronda pasa a **fondeada**.
- Quien recibe toca **"Recibí"**; la ronda se cierra y se abre la siguiente.
- La sección de eventos de la tanda registra cada paso (pago recibido, ronda fondeada, confirmación).

Por dentro, al llegar el webhook de Pey el sistema:

1. Verifica la firma Standard Webhooks sobre el **cuerpo crudo** y la ventana de tiempo.
2. Ubica la cuota por la metadata del QR.
3. **Confirma el pago con `GET /transaction/{id}`** (estado y monto exacto) antes de acreditar.
4. Aplica la transición de forma **idempotente**: el mismo webhook o el mismo `transactionId` no acredita dos veces; un monto distinto queda como `mismatch`.
5. Si el webhook se pierde, la **conciliación** programada consulta las transacciones del QR y acredita el pago.

Si una cuota está vencida o por vencer, la tarea programada envía un **push CoDi** de recordatorio (máximo uno cada 24 h). [CONFIRMAR TRAS PRUEBA REAL: banco(s) donde se vio llegar el push].

## 5. Cómo correr las pruebas

Requisitos: Python 3.11 o superior. No se necesitan credenciales de Pey ni de AWS: las pruebas usan memoria y DynamoDB simulado (moto).

```bash
cd code/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q
```

Resultado esperado: todas las pruebas en verde (447 passed). Cubren validación de CLABE, firma de webhooks (incluye cuerpo alterado y timestamp vencido), idempotencia, montos distintos, confirmación con la API, conciliación, recordatorios y los handlers HTTP.

Infraestructura (opcional, sin desplegar):

```bash
cd code/backend/infra
cdk synth
```

Genera la plantilla de CloudFormation (API Gateway, Lambdas en Python, DynamoDB, Secrets Manager y la regla programada) sin necesidad de cuenta AWS.

## 6. Limitaciones conocidas

- **Pago real obligatorio**: Pey no tiene sandbox, así que cualquier cobro de prueba es dinero real (usamos $1.00).
- **Activación de CLABEs**: registrar una CLABE en Pey puede tardar hasta 5 días hábiles. Si alguna no estaba activa, la demo usa el modo `collector` (todo a la cuenta del equipo). [CONFIRMAR TRAS PRUEBA REAL: qué modo quedó en la demo].
- **Push CoDi**: algunos bancos no muestran la notificación push; el QR siempre funciona.
- **Autenticación sencilla**: cada integrante entra con una liga con token firmado (HMAC). Para producción haría falta verificación por OTP o sesión.
- **Prototipo de hackatón**: no custodia dinero, no presta y no cobra intereses; las cuestiones regulatorias de registrar CLABEs de terceros bajo una misma API key están pendientes de confirmar con Pey.
- [CONFIRMAR: cualquier otra falla observada en la prueba real, p. ej. formato del QR en algún banco].

## 7. Contacto

Si algo no carga, escríbannos: [CORREO DE CONTACTO].
