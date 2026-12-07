# 03 · Referencia práctica de la API de Pey

Fuente verificada (2026-12-06, agente A): `https://docs.pey.mx/openapi.json` (OpenAPI 3.1.1, "CoDi API", `info.version` **2026-10-20**) y las páginas de docs.pey.mx `/docs/webhooks/*`, `/docs/types/*`, `/docs/changelog/bank-accounts/`, `/docs/tutorials/use-cases/display-codi-qr/`. Las citas `§ POST /codi/qr` se refieren a `paths` del OpenAPI.

- Base: `https://api.pey.mx` (`servers[0]`, único entorno). Auth: `Authorization: Bearer <API_KEY>` (`components.securitySchemes`, `scheme: bearer`).
- Cliente: `code/backend/tanda_core/pey_client.py` (pruebas de contrato en `tests/test_pey_client.py`).

## Hechos que condicionan el diseño
- **No hay sandbox** (`info.description`: "A dedicated test environment is coming soon"). Se prueba en producción con **$0.01 MXN**.
- **No hay idempotency key**: ningún endpoint la declara (ni header ni campo). Nunca reintentes un POST a ciegas. En el cliente: timeout/error de red/500/502/504 en POST → `PeyUnknownOutcome` (concilia con GET). Solo **503** (documentado como "endpoint temporarily under maintenance", tipos `SERVICE_UNAVAILABLE|FLAGS_UNAVAILABLE`) se reintenta 1 vez en POST.
- **Montos en pesos MXN como `number`** (no centavos) en todos los requests/responses y webhooks. Internamente usamos centavos: `models.to_pesos(cents)` al llamar y `models.to_cents(pesos)` al leer. El cliente rechaza montos con más de 2 decimales.
- **QR y push aceptan `bankAccountId`** (§ POST /codi/qr, § POST /codi/pn): la cuenta debe estar `codiStatus: ACTIVE`; si se omite va a la cuenta CoDi de la API key. **Payment links NO** lo aceptan (§ POST /payment-link/create no tiene el campo).
- **Registrar CLABE tarda hasta 5 días hábiles** en `ACTIVE` (§ POST /bank-account). 🚨 Riesgo #1 del calendario (ver 08).
- **Un QR puede pagarse más de una vez hasta que expira** (§ POST /codi/qr `expiration`; webhook QR: "Each payment sends its own event with a different transactionId"). `expiration: 0` = nunca expira. ⇒ La idempotencia por `transactionId` + estado de la contribución es obligatoria.
- **El id de un QR (IDC) no es una transacción** (§ GET /transaction/{id}): para pagos de un QR usa `GET /transaction/codi/qr/{id}`.
- CLABE de prueba publicada: `012180015826225713`.
- Webhooks con **Standard Webhooks** (`webhook-id`, `webhook-timestamp`, `webhook-signature`, secreto `whsec_...`). `webhook-id` es la llave de idempotencia (docs `/webhooks/introduction`). **Verifica sobre el cuerpo CRUDO.**

## Endpoints (todos verificados en `paths` del OpenAPI)
| Acción | Método y ruta | Request | Respuesta OK |
|---|---|---|---|
| Crear QR CoDi | `POST /codi/qr` | `amount` (req, ≥0; 0 = monto libre), `concept` (≤40), `expiration` (int s; 0 o ≥360; default 0), `numRef` (`^[0-9]{1,7}$`, default `"0"`), `generateImage` (bool, default false), `bankAccountId`, `metadata` | **201** `{id (IDC Banxico), qrString, qrImage}` |
| Push CoDi | `POST /codi/pn` | `amount` (req, >0, ≤1,000,000), `phoneNumber` (req, `^[0-9]{10}$`), `concept` (sin máximo documentado), `expiration` (≥360, default 360), `numRef`, `bankAccountId`, `metadata` | **200** `{transactionId, codiId (folio Banxico 20 dígitos)}` |
| Registrar cuenta | `POST /bank-account` | `alias` (1–255), `name` (1–255), `clabe` (`^[0-9]{18}$`, dígito verificador válido, banco con CoDi), `entity` (`BUSINESS`\|`PERSON`, **requerido**), `taxId` (12–13) | **200** `{id, codiStatus}` (nace `PENDING`) |
| Consultar cuenta | `GET /bank-account/{id}` | — | `{id, alias, name, clabe, entity, taxId?, codiStatus: PENDING\|PROCESSING\|ACTIVE\|ERROR, errorMessage?, dateCreated}`; 404 `BANK_ACCOUNT_NOT_FOUND` |
| Transacción | `GET /transaction/{id}` | — | `{id, status: PENDING\|PAID, amount, amountBreakdown{base,tip,fee}, currency, paymentMethod: CARD\|CODI, payableType: PAYMENT_LINK\|API_CODI_QR\|API_CODI_PN, payableId, description, applicationFee, dateCreated, datePaid?, metadata}`; 404 `NOT_FOUND` |
| Transacciones de un QR | `GET /transaction/codi/qr/{id}?nextToken=` | — | `{items: [...≤20, más nuevas primero], nextToken: string\|null}` (items con `status` PENDING\|PAID) |
| Transacciones de la API key | `GET /transaction/api-key?nextToken=` | — | `{items: [...≤80], nextToken}` |
| Transacciones de una cuenta | `GET /transaction/bank-account/{id}?nextToken=` | — | `{items: [...≤80, solo PAID, solo CoDi], nextToken}`; `metadata.externalMetadata` documentado |
| Payment link | `POST /payment-link/create` | `amount` (>0), `successUrl`, `backUrl` (HTTPS), `hasTip`, `clientReferenceId` (≤255), `metadata`, `isMultiplePayments` | **200** `{id, url}` |
| Actualizar payment link | `POST /payment-link/update` | `paymentLinkId`, `amount` (>0; se redondea a 2 decimales) | **200** `{id, amount}`; 409 `PAYMENT_LINK_NOT_PENDING` |
| Consultar payment link | `GET /payment-link/{id}` | — | `{id, amount, status: PENDING\|PROCESSING\|PAID\|PARTIAL, ..., remainingAmount, transactionCount, transactions[]}` |

**metadata** (QR, push, payment link): ≤50 pares, clave ≤40, valor escalar (string/number/boolean/null) ≤500; **Pey lo devuelve todo como string**. El cliente lo convierte a `str()` antes de enviar (`True` → `"True"`, `2` → `"2"`) para que lo que leemos de vuelta sea idéntico a lo que mandamos.

**`qrImage`**: PNG en **base64** (`format: byte`, "base64-encoded PNG (image/png)"), sin prefijo `data:` documentado → el front debe usar `data:image/png;base64,<qrImage>`. Solo viene si `generateImage: true`; puede ser **`null`** si la imagen falló (el QR sí se creó) → siempre tener respaldo dibujando `qrString`. Generarla hace más lento el endpoint.

**Paginación**: parámetro de query **`nextToken`**; campo de respuesta **`items`** + **`nextToken`** (`null` al final). Helper: `PeyClient.iter_pages(lambda t: c.list_qr_transactions(qr_id, t))`.

## Errores
Forma (todas las rutas): `{"error": {"type", "message", "requestId"}}` → `PeyError(status, type, message, request_id, body)`.
Tipos documentados: 400 `INVALID_REQUEST|INVALID_PARAMETER(S)|INCOMPLETE_PARAMETERS|INVALID_AMOUNT|INVALID_STATE|PEY_CONSISTENCY_ERROR|BAD_REQUEST|INVALID_CLABE` (payment link: `AUTH_ERROR|REQUEST_PARSING_ERROR|INVALID_URL|INVALID_HAS_TIP|INVALID_CLIENT_REFERENCE_ID`), 403 `FORBIDDEN`, 404 `NOT_FOUND|BANK_ACCOUNT_NOT_FOUND`, 409 `PAYMENT_LINK_NOT_PENDING|CONCURRENT_UPDATE`, 429 `CALL_LIMIT_REACHED`, 500 `INTERNAL_SERVER_ERROR`, 503 `SERVICE_UNAVAILABLE|FLAGS_UNAVAILABLE`.
Política del cliente: GET reintenta red/429/5xx (3 intentos, backoff 0.5 s, 1 s) y al final lanza `PeyError` con `.retriable=True` (status 0 `NETWORK` si fue red). POST: ver arriba.

## Eventos de webhook (docs `/docs/webhooks/*`; el OpenAPI trae `webhooks: {}` vacío)
Cuerpo **plano** (sin envoltura `data`), campo `type` con el evento.
- `codi.qr.payment_received`: `{type, amount (pesos), apiKeyId, bankAccountId?, codiQrId (IDC), concept, datePaid (unix s), metadata, numRef, transactionId}`. Un evento por cada pago del QR.
- `codi.pn.payment_received`: igual sin `codiQrId`.
- `metadata` (tipo "Metadata Response"): `clabe` (del **pagador**, 18 dígitos — dato sensible, no mostrar), `bankCode`, `accountType`, `description`, `trackingKey` (clave de rastreo Banxico), `externalMetadata` (nuestra metadata, valores string).
- `bankAccountId` en QR/PN solo viene si se mandó al crear.
- `bank.account.updated`: **verificado**. Solo se envía en la transición a `ACTIVE` (PENDING/PROCESSING/**ERROR no generan webhook** → hay que sondear `GET /bank-account/{id}`). Payload: `{type, bankAccountId, name, ownerType ("API_KEY"), ownerId, taxId?, codiStatus ("ACTIVE"), clabe, entity}` — sin `alias`, `errorMessage` ni `dateCreated`.
- `payment_link.status_updated`: existe (no lo usamos).

## Patrón de procesamiento (ya implementado)
1. Verificar firma sobre cuerpo crudo (±5 min). 2. Parsear. 3. Buscar contribución por `metadata.externalMetadata`. 4. **Confirmar con `GET /transaction/{id}`** (`status == "PAID"` y `amount`). 5. Transición idempotente (contribución ya pagada → `duplicate`; `claim_transaction` impide que un tx pague dos cuotas). 6. Responder 200; si Pey falla, 500 para que reintente.

## ⚠️ No verificado (no está en el OpenAPI ni en las docs)
- Vigencia **máxima** de un QR/push (`expiration` no tiene `maximum`).
- Monto máximo de un QR (solo `minimum: 0`; el push sí tiene ≤1,000,000) y límites por cuenta nueva.
- Decimales aceptados en `amount` de QR/push (solo `/payment-link/update` dice que redondea a 2).
- Longitud máxima de `concept` en push.
- Si un 503/429 en POST garantiza "no procesado" (lo asumimos para 503 por la descripción "under maintenance").
- Política de reintentos de webhooks de Pey (cuántas veces / por cuánto tiempo) y tolerancia del timestamp.
- Si el webhook de QR llega para pagos a `bankAccountId` de terceros con la misma forma (la doc dice que sí incluye `bankAccountId`).
- Valores de `datePaid`/`dateCreated`: documentados como unix **segundos** (webhook) — en GET solo dice "Unix timestamp".
- Nada se ha ejecutado contra producción: correr `scripts/smoke_pey.py --yes` con $0.01.
