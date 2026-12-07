# 03 · Referencia práctica de la API de Pey

Fuente: https://docs.pey.mx/openapi.json y skill `pey-codi` (leídos 2026-12-06). Base: `https://api.pey.mx`. Auth: `Authorization: Bearer <API_KEY>`.

## Hechos que condicionan el diseño
- **No hay sandbox.** Se prueba en producción con **$0.01 MXN** (no se devuelve).
- **No hay idempotency key.** Nunca reintentes un POST a ciegas; si hay timeout, reconcilia con GET (`PeyUnknownOutcome` en el cliente).
- **Una API key puede tener varias CLABEs** (`bankAccountId`). **QR y push aceptan `bankAccountId`** → el dinero va directo a esa cuenta. Los **payment links NO** (van a la cuenta de la API key).
- **Registrar CLABE puede tardar hasta 5 días hábiles** en quedar `ACTIVE`. 🚨 **Es el riesgo #1 del calendario** (ver 08).
- CLABE de prueba publicada: `012180015826225713`.
- Webhooks con **Standard Webhooks** (`webhook-id`, `webhook-timestamp`, `webhook-signature`, secreto `whsec_...` base64). **Verifica sobre el cuerpo CRUDO.**

## Endpoints usados
| Acción | Método y ruta (según OpenAPI) | Notas |
|---|---|---|
| Crear QR CoDi | `POST /codi/qr` | amount, expiration (s, ≥360 o 0), numRef (1–7 dígitos), concept (≤40), bankAccountId, metadata, generateImage |
| Push CoDi | `POST /codi/pn` | phoneNumber 10 dígitos; algunos bancos no la reciben |
| Registrar cuenta | `POST /bank-account` | alias, name, clabe, entity; estado `codiStatus` |
| Consultar cuenta | `GET /bank-account/{id}` | `PENDING/PROCESSING/ACTIVE/ERROR` |
| Transacción | `GET /transaction/{id}` | fuente de verdad del pago |
| Transacciones de un QR | `GET /transaction/codi/qr/{id}` | para conciliar webhooks perdidos |
| Payment link | `POST /payment-link/create` | no admite bankAccountId |
⚠️ Las rutas exactas están codificadas en `code/backend/tanda_core/pey_client.py`; **contrástalas con docs.pey.mx/openapi.json** antes de depender de ellas (el cliente se escribió desde el OpenAPI pero no se ejecutó contra producción).

## Eventos de webhook
- `codi.qr.payment_received`, `codi.pn.payment_received`: llevan `transactionId`, `amount`, `datePaid`, `metadata.externalMetadata` (tu metadata), `metadata.trackingKey`.
- `bank.account.updated`: ⚠️ payload NO verificado; por eso el código también **sondea** `GET /bank-account/{id}` (el evento no avisa de `ERROR`).

## Patrón de procesamiento (ya implementado)
1. Verificar firma sobre cuerpo crudo (±5 min). 2. Parsear. 3. Buscar contribución por metadata. 4. **Confirmar con `GET /transaction/{id}`** (estado PAID y monto). 5. Transición idempotente (contribución ya pagada → `duplicate`; `claim_transaction` impide que un tx pague dos cuotas). 6. Responder 200; si Pey falla, 500 para que reintente.

## No verificado
Vigencia máxima de QR, nombre del parámetro de paginación (`nextToken`), formato de `qrImage` (¿base64 PNG?), límites de monto por transacción.
