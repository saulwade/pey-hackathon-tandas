# Contratos compartidos entre agentes (líder: Claude Code)

Si necesitas cambiar algo de aquí, **no lo hagas en silencio**: déjalo anotado en tu reporte final y en `docs/DECISIONS.md`.

## Dueños de archivos (exclusivos)
| Agente | Archivos |
|---|---|
| A · Contrato Pey | `code/backend/tanda_core/pey_client.py`, `code/backend/tests/test_pey_client.py` (nuevo), `docs/03-pey-api.md`, notas en `docs/13-preguntas-abiertas.md` (sección "Del agente A") |
| B · Backend | `tanda_core/{service,repo,models,webhooks,clabe}.py`, `handlers/{api,webhook,wiring,reminders}.py`, `tests/{conftest,test_service,test_basics,test_handlers}.py` + tests nuevos `tests/test_b_*.py` |
| C · Front | `code/web/**`, `docs/screenshots/**` |
| D · Infra/CI | `code/backend/infra/**`, `tests/test_infra.py` (nuevo), `Makefile` (raíz), `.github/**`, `scripts/deploy.sh` (raíz), `docs/06-arquitectura.md` |
| E · Bounty WP | `code/bounty-woocommerce/**`, `code/backend/orders_core/**`, `handlers/orders_api.py`, `tests/test_orders*.py`, `docs/09-bounties.md` |
| F · Entrega/Video | `submission/**`, `video/**` |
| Líder | `README.md`, `STATUS.md`, `CLAUDE.md`, `docs/DECISIONS.md`, `docs/CONTRACTS.md`, `.gitignore`, `requirements*.txt` |

Todos pueden **leer** todo. Si necesitas que otro agente cambie algo, escríbelo en tu reporte final ("PEDIDOS A OTROS").

## Reglas comunes
- Dinero en centavos enteros. Runtime Lambda: solo stdlib + boto3. UI en español de México. Usuario: "Saul".
- Nada de secretos en archivos; nada de teléfonos ni CLABEs completas en vistas públicas ni logs.
- No llamar a Pey real, no `cdk deploy`, no credenciales.
- `cd code/backend && pytest -q` en verde antes de terminar. Commit en tu rama al final (mensaje en español).

## PeyClient (firmas públicas estables — agente A puede corregir rutas/campos INTERNOS)
```
PeyClient(api_key, *, base_url=..., timeout=..., transport=..., max_amount_mxn=None)
create_qr(amount, *, expiration=..., num_ref=None, concept=None, bank_account_id=None, metadata=None, generate_image=...) -> dict
create_push(amount, phone, *, ...) -> dict
register_bank_account(alias, name, clabe, *, entity="PERSON", tax_id=None) -> dict
get_bank_account(id) -> dict ; get_transaction(id) -> dict
list_qr_transactions(qr_id, next_token=None) / list_api_key_transactions / list_bank_account_transactions
create_payment_link(...) / get_payment_link(id)
Excepciones: PeyError(status, type_, message, request_id, body), PeyUnknownOutcome(PeyError)
```
Los dicts devueltos son la respuesta cruda de Pey (o normalizada si A lo decide: documentarlo). Si A cambia nombres de campos que consume `service.py`/`orders_core` (p.ej. `id`, `qrString`, `qrImage`, `codiStatus`, `status`, `amount`, `trackingKey`), lo reporta y el líder pasa el cambio a B y E.

## Webhook (Standard Webhooks)
Headers `webhook-id`, `webhook-timestamp`, `webhook-signature`; secreto `whsec_<base64>`. Verificación sobre el cuerpo **crudo**. Eventos usados: `codi.qr.payment_received`, `codi.pn.payment_received`, `bank.account.updated`. Ruteo: si el cuerpo trae `orderId` en metadata → `OrdersService.handle_webhook(headers, raw, secret)`; si no → `TandaService.handle_webhook(headers, raw, secret)`.

## API HTTP (consumida por el front C y el plugin E)
```
GET  /health
POST /tandas {name, contributionMxn, frequency: weekly|biweekly|monthly, maxMembers, mode: direct|collector} -> 201 {id, status}
GET  /tandas/{id}                -> ledger público {tanda:{name, contributionMxn, frequency, currentRound, maxMembers, status, ...}, members:[...], rounds:[{round, recipient:{slot,name}, status, collectedMxn, potMxn, contributions:[{slot,name,status,trackingKey}]}]}
GET  /tandas/{id}/events
POST /tandas/{id}/members {name, phone, clabe?, consent:true, slot?} -> 201 {memberId, slot, bankStatus, memberToken}
POST /tandas/{id}/start  [org] {startDate:"YYYY-MM-DD", allowPendingAccounts?} -> {status, currentRound}
POST /tandas/{id}/rounds/{n}/charge  [miembro] -> {qrImage?, qrString, amountMxn, expiresAt, ...}
POST /tandas/{id}/rounds/{n}/confirm [receptor] -> {round, status}
POST /tandas/{id}/rounds/{n}/dispute [receptor] {note} -> {round, status}
Auth: headers X-Member-Id + X-Member-Token.  Errores: {error: code, message}.
POST /orders  (X-Store-Id, X-Store-Token) {amountMxn, reference, description} -> 201 orden
GET  /orders/{id}
```
B puede **agregar** campos/rutas (p.ej. expiración/rotación de token: si cambia el formato del token, mantener compatibilidad o avisar). C debe tolerar campos extra y leer `error` en fallos. Si B cambia algo de esta forma, lo documenta aquí al final en "Cambios de B".

## GSI para tandas activas
`GSI1`: partition key `gsi1pk` (S), sort key `gsi1sk` (S), projection ALL.
Para el ítem META de una tanda: `gsi1pk = "TANDA_STATUS#<status>"`, `gsi1sk = "<created_at iso o ts>#<id>"`.
B lo escribe/consulta en `DynamoRepo` y crea el índice en la tabla de moto (conftest). D lo declara en CDK.

## Cambios de A / B / E (los agentes anexan aquí)

### Cambios de A (contrato Pey verificado con openapi.json v2026-10-20)
- **Firmas públicas sin cambios.** Agregados opcionales: `PeyClient(..., get_attempts=3)`, `update_payment_link(link_id, amount)` (`POST /payment-link/update`), `PeyClient.iter_pages(fetch, max_pages=50)`, propiedad `PeyError.retriable`, kwargs opcionales en `PeyUnknownOutcome(detail, *, status, type_, request_id, body)`.
- **Comportamiento nuevo:** POST con 500/502/504 → `PeyUnknownOutcome` (antes `PeyError`; sigue siendo subclase de `PeyError`). Montos con >2 decimales, NaN, bool o str → `ValueError`. `expiration` debe ser `int`. `clientReferenceId` > 255 → `ValueError` (antes se truncaba). `nextToken` y los ids en ruta ahora se codifican en URL.
- **Nombres reales de campos (los dicts son la respuesta cruda de Pey, sin normalizar):**
  - `list_*_transactions` devuelve **`{"items": [...], "nextToken": str|null}`** — NO `transactions`. `service.py`/`orders_core` ya caen a `items` (`page.get("transactions", page.get("items", []))`), pero `tests/conftest.py::FakePey.list_qr_transactions` devuelve `{"transactions": ...}` (forma no real) → B debería cambiarlo a `{"items": ..., "nextToken": None}` y paginar con `nextToken`.
  - Cada item y `GET /transaction/{id}` usan **`id`** (no `transactionId`), `status` `PENDING|PAID`, `amount` en pesos, `datePaid` unix. Los items del listado de QR pueden venir `PENDING` → `tanda_core/service.py::reconcile_round` usa `tx.get("status", "PAID")` (default PAID): mejor default `""` como hace orders_core.
  - `create_qr` → `{id, qrString, qrImage}` (`qrImage` PNG base64 sin prefijo `data:`, o `null`). Sin cambios.
  - `create_push` → `{transactionId, codiId}`. Sin cambios.
  - `register_bank_account` → `{id, codiStatus}`; `get_bank_account` → `{id, ..., codiStatus, errorMessage?}`. Sin cambios.
  - Webhook `bank.account.updated`: el id viene en **`bankAccountId`** (no `id`) y trae `codiStatus: "ACTIVE"`; solo se envía al activarse. El alias `bank_account.updated` en `service.py` no existe en la doc (inofensivo).
  - Webhooks QR/PN: cuerpo plano `{type, amount, apiKeyId, bankAccountId?, codiQrId (solo QR), concept, datePaid, metadata{clabe, bankCode, accountType, description, trackingKey, externalMetadata}, numRef, transactionId}`. Coincide con lo que ya consume `service.py`/`orders_core`. `metadata.clabe` es la CLABE del **pagador**: no guardarla ni mostrarla.

### Cambios de B (backend y seguridad)
**HTTP (front C debe ajustar lo marcado con ⚠️):**
- ⚠️ `POST /tandas/{id}/members` → 201 `{memberId, slot, bankStatus, memberToken, memberTokenExpiresAt}`. `memberToken` es **opaco** con formato `v1.<exp>.<gen>.<hmac>`, expira a los **90 días** (`memberTokenExpiresAt`, Unix s). El formato viejo (HMAC sin expiración) **ya no se acepta** (no hay nada desplegado).
- ➕ `POST /tandas/{id}/members/{memberId}/token` [ese mismo miembro, headers X-Member-Id/X-Member-Token vigentes] → 200 `{memberToken, memberTokenExpiresAt, refreshAfter}`. Invalida todos los tokens previos de ese miembro. El front debe guardar el nuevo y rotar cuando `now > refreshAfter` (15 días antes de expirar). Token expirado → 401 `token_expired` (no hay recuperación sin OTP: riesgo conocido).
- ⚠️ `POST /tandas/{id}/rounds/{n}/charge` → agrega `expiresAt` (Unix s) además de `expiresInSeconds`.
- ⚠️ Errores: cuerpo `{error, message[, retryAfterSeconds][, peyType]}`; header `retry-after` en 429/503. Códigos nuevos/cambiados:
  - 400: `bad_json` (JSON mal formado / no objeto), `bad_name`, `bad_amount` (0.01–50,000.00, máx. 2 decimales), `bad_frequency`, `bad_mode`, `bad_max_members` (3–30), `bad_phone` (10 dígitos; tolera espacios, guiones y +52), `bad_clabe`, `bad_slot`, `bad_start_date` (AAAA-MM-DD, entre hoy−31 y hoy+366 días), `bad_note` (≤300), `bad_round`, `consent_required` (`consent` debe ser `true` booleano).
  - 401 `unauthorized` | `token_expired`. ⚠️ 403 `not_organizer` (antes 401) al iniciar sin ser organizador; 403 `not_recipient` (antes 400).
  - 409: `tanda_not_open`, `tanda_full`, `slot_taken`, `phone_already_joined` (nuevo), `tanda_not_full`, `accounts_not_active`, `round_not_collecting`, `already_paid`, `round_not_funded`, `already_confirmed` (nuevo: confirmación doble), `round_not_disputable` (nuevo), `recipient_account_not_active` (antes 400).
  - 413 `body_too_large` (>16 KB). 429 `rate_limited`.
  - Pey: ⚠️ `pey_charge_failed` / `pey_bank_account_failed` ahora **422** (antes 502) con `peyType`; 503 `pey_unavailable` | `pey_rate_limited` | `pey_unknown_outcome` | `charge_in_doubt` (con `retryAfterSeconds`); 502 `pey_auth_failed` | `pey_bad_response`; 422 `charge_not_allowed` (tope de seguridad del cliente).
  - 500 `internal` (nunca se filtran trazas).
- Límites (ventana fija, DynamoDB `RL#...` con `ttl`): crear tanda 20/h por IP; unirse 60/10 min por IP y 40/10 min por tanda; auth fallida 30/10 min por IP y 10/10 min por miembro (mientras dure, ni el token correcto pasa); cobrar 6/10 min por miembro; rotar 5/h por miembro. IP = `requestContext.identity.sourceIp` (se guarda hasheada).
- `GET /tandas/{id}/events`: `data` ya no incluye `member` (id interno). `double_payment` y `charge_unknown_outcome` son tipos de evento nuevos (sin PII).
- Webhook: 413 si el cuerpo > 256 KB; 400 si base64 inválido; 500 si `GET /transaction` falla (Pey reintenta). Eventos aceptados: `codi.qr.payment_received`, `codi.pn.payment_received`, `bank.account.updated` (se quitó el alias inexistente).

**Python (TandaService; firmas existentes sin cambios de nombres/kwargs):**
- `create_tanda`/`add_member`/`start_tanda`/`dispute_round` aceptan valores **crudos** del JSON y validan/normalizan (p.ej. `start_date` puede ser `date` o `"AAAA-MM-DD"`, `max_members` `"12"`). `TandaError(code, message, *, http_status=None, retry_after=None, extra=None)`.
- Nuevos: `issue_member_token(tid, mid, app_secret)`, `authenticate_member(tid, mid, token, app_secret) -> Member`, `rotate_member_token(tid, mid, app_secret)`. `handlers.api.make_token` se eliminó (usar los anteriores).
- Modelos: `Member.token_gen: int = 0`, `Contribution.charge_unknown_at: Optional[int] = None` (con default: ítems viejos siguen leyendo).
- Repo: `put_tanda(t, *, expected_status=None) -> bool` (escribe `gsi1pk/gsi1sk`), `put_round(r, *, expected_status=None) -> bool`, `put_contribution(c, *, unless_status=None) -> bool` (condicionales), `list_tandas` = Query a `GSI1` (**ya no hay Scan**), `incr_counter/get_counter` (UpdateItem ADD). Acciones DynamoDB usadas: GetItem, PutItem (con ConditionExpression), UpdateItem, Query (tabla e `index/GSI1`). Nada más.
- Módulos nuevos (B): `tanda_core/validation.py`, `tanda_core/security.py` (tokens + RateLimiter), `tanda_core/logs.py` (`log(event, level, **campos)` JSON a stdout con enmascarado de teléfonos/CLABEs/tokens/llaves; `LOG_LEVEL`), `tanda_core/peyfields.py` (**único lugar** donde se leen campos de Pey; si A cambia nombres, se ajusta ahí).
- Pey sin idempotency key: si `create_qr` da `PeyUnknownOutcome`, la cuota queda en `charge_unknown_at` y durante 60 s el cobro responde 503 `charge_in_doubt` sin llamar a Pey; después se permite un QR nuevo (el anterior nadie lo vio). Si ya había un QR conocido, antes de crear otro se concilia con `list_qr_transactions` (solo `PAID` cuenta) y, si ya se pagó, responde 409 `already_paid`.
- Pagos: un QR puede pagarse varias veces → la cuota se acredita una sola vez (escritura condicional); un segundo pago queda como evento `double_payment` (para devolución fuera de la app). Mismo `transactionId` en otra cuota → `duplicate_other`.

### Cambios de E (contrato /orders, v0.2.0 del plugin)
- `POST /orders` `{amountMxn (número o "123.45", >0, ≤50000, máx 2 decimales), reference [A-Za-z0-9._:#/-]{1,60}, description? ≤120}` → 201 nueva · 200 `reused:true` (misma tienda+referencia+monto y vigente) · 409 `reference_conflict`/`order_in_progress` · 400 `bad_amount|bad_reference|bad_description|bad_body` · 502 `pey_charge_failed|pey_unknown_outcome`.
- Cuerpo: `{orderId, reference, status, amountMxn, amountCents, currency:"MXN", createdAt, expiresAt, paidAt, trackingKey, anomalies[{kind, amountCents, paidAt}], qrId, qrString, qrImage, expiresInSeconds}`.
- `GET /orders/{id}`: igual sin `qr*`; concilia con Pey si `pending`/`expired`.
- `GET /orders?status=pending|paid|expired|paid_late&from=&to=&limit=1..100&cursor=` → `{orders, count, nextCursor}`.
- Estados: `pending → paid` (PAID por monto exacto dentro de vigencia+120 s) · `expired` · `paid_late` (pago real confirmado fuera de vigencia). Pagos extra → `anomalies`.
- Ítems: `ORDER#<oid>/META`, `STORE#<id>/ORDER#<ts>#<oid>`, `STOREREF#<id>#<ref>/META`. Solo Get/Query/PutItem condicional.

### Cambios de G (revisión de seguridad, ver docs/15-revision-seguridad.md)
- **Nuevo error 503 `server_misconfigured`** en `POST /tandas/{id}/...` (unirse, token, start, rounds) y en todo `/orders*` cuando `APP_SECRET` falta, es corto o es un marcador (`CAMBIAR`, etc.). Antes se aceptaban tokens firmados con el marcador público. `GET` públicos y `POST /tandas` no cambian. El front ya lo trata como error 5xx genérico (`ERRORS.internal`, app.js:290).
- **Secretos fail-closed** en el cargador (`handlers/wiring.get_secrets`): `APP_SECRET` < 24 caracteres o marcador → `""`; `PEY_WEBHOOK_SECRET` sin `whsec_` o con llave < 16 bytes → `""` (todos los webhooks → 401); `PEY_API_KEY` marcador → `""`. Se loguea `secret_not_configured` (solo el nombre).
- **Ruteo del webhook**: se decide por `metadata.externalMetadata.orderId` del JSON (y sin `tandaId`), ya no por buscar `orderId` en el cuerpo crudo. Mismo contrato documentado arriba, implementación corregida.
- **Confirmación de pago**: si `GET /transaction/{id}` trae nuestra metadata (`metadata.externalMetadata`), debe coincidir con la cuota/orden del webhook; si no → `not_confirmed`. Sin cliente Pey (`PEY_API_KEY` vacío) un webhook de tanda ya **no** acredita (`not_confirmed`), igual que órdenes.

### Cambios del 7 dic (cierre de G-7/G-8/G-13)
- **Nuevo** `POST /tandas/{id}/slots/{n}/recover` (auth `X-Member-Id`/`X-Member-Token` de **quien organiza**) → 200 `{memberId, slot, memberToken, memberTokenExpiresAt}`; 401 sin auth, 403 `not_organizer`, 404 `not_found` (lugar vacío), 429 (20/h por tanda). Sube `token_gen` del integrante: su token anterior deja de servir. Va por lugar porque el `memberId` no es público.
- `memberTokenExpiresAt` ya no es siempre +90 días: `TandaService.member_token_ttl(frequency, max_members)` = periodo × integrantes + 30 días, entre 90 y 420 días. El front sigue tratando el token como opaco.
- Front: ruta `#/t/<id>/acceso?m=&k=&s=&e=` guarda el acceso reemitido y se reemplaza en el historial.
- CDK: `-c waf=false` / `-c waf_ip_limit=N`; con `web=true` la CSP va como cabecera de CloudFront (`WebHeaders`).
- **Pey real (7 dic):** `GET /transaction` trae `payableType`/`payableId` y NO `externalMetadata`. `peyfields.tx_payable(tx)`; `Contribution.past_qr_ids: list` (default `[]`, ítems viejos leen bien). Conciliación revisa el QR actual y los anteriores.

### Cambios de CORE (7 dic): cumplimiento §7 + "Pagar desde este cel" + WhatsApp
- ⚠️ **Sin modo collector para usuarios.** `POST /tandas` con `mode:"collector"` → **400 `mode_not_allowed`**. `mode` es opcional; el único valor aceptado es `direct` (default). Valor desconocido sigue siendo 400 `bad_mode`. `TandaService(..., allow_collector=False)` por defecto (solo `True` literal lo activa, y solo lo hacen los fixtures de pytest); `handlers/wiring.py` lo fija en `False` y no hay variable de entorno ni campo de request que lo active. Tandas collector ya guardadas: `charge`/`push` → 409 `mode_not_allowed` y `run_reminders` las salta.
- ➕ `POST /tandas/{id}/rounds/{n}/push` [miembro, `X-Member-Id`/`X-Member-Token`], cuerpo ignorado → 200 `{sent:true, phoneLast4, amountMxn, expiresInSeconds:600}`. Llama `PeyClient.create_push` (`POST /codi/pn`) al **celular registrado** de ese miembro (nunca a uno del request), por su cuota, con `bank_account_id` de quien recibe y `metadata {tandaId, round, memberId, slot, kind:"cuota"}` → el webhook `codi.pn.payment_received` acredita igual que el QR (el amarre por `payableId` sigue aplicando solo a `API_CODI_QR`).
  - Mismas validaciones que `charge`: 404 `contribution_not_found` (incluye a quien recibe), 409 `round_not_collecting` | `already_paid` | `recipient_account_not_active`, 503 `charge_in_doubt` (QR en duda).
  - Nuevos: 503 **`push_in_doubt`** (Pey no respondió a una push previa; no se reenvía durante 600 s, con `retryAfterSeconds`), 422 **`pey_push_failed`** (Pey rechazó, `peyType`), 409 `push_not_available` (sin celular). 429 `rate_limited`: bucket `push_member` 3/10 min por miembro.
  - Evento público nuevo `push_sent {round, slot}` (y `push_unknown_outcome {round, slot}`), sin PII. Modelo: `Contribution.push_sent_at`, `push_unknown_at` (default `None`).
  - Ojo: la notificación no llega a todos los bancos; el front deja el QR como alternativa. Un pago por push no se puede conciliar con `list_qr_transactions` (solo llega por webhook).
- Front: "Pagar desde este cel" (principal en móvil, secundario en escritorio), "¿Quién falta? Avisar por WhatsApp" en la ronda en curso y "Mandar recordatorio por WhatsApp" en la vista de pago (`navigator.share` en celular o `https://wa.me/?text=`; solo nombres abreviados públicos + link).
- Mock (`code/web/dev/mock_server.py`): `--autopay` también aplica a `/push` (webhook pn); `POST /dev/autopay {charge, push}`; `POST /dev/pay {..., kind:"qr"|"pn"}`; `POST /dev/pushes` (solo últimos 4 dígitos).
### Cambios del agente SHOPIFY (bounty Shopify, opcional con `-c shopify=true`)
- **Nuevos módulos (dueño: agente SHOPIFY)**: `code/backend/shopify_core/**`, `handlers/shopify_api.py`, `tests/test_shopify.py`, `code/bounty-shopify/**`. No cambia `tanda_core/`, `orders_core/`, `handlers/api.py` ni el contrato `/orders`.
- **`handlers/webhook.py`**: tras `OrdersService.handle_webhook`, si `SHOPIFY_SHOP` está definido llama `shopify_api.notify_codi_result(result)` (nunca lanza; órdenes que no son de Shopify se ignoran). Respuesta a Pey sin cambios.
- **Rutas** (Lambda `ShopifyFn`, recurso `/shopify/{proxy+}`; sin `shopify=true` caen al proxy del API → 404):
  - `POST /shopify/webhooks` — HMAC `X-Shopify-Hmac-Sha256` → 200 `{status: awaiting_payment|duplicate|ignored|cancelled|ok, reason?}` · 401 · 400 · 413.
  - `GET /shopify/payment?order=<id|gid>&c=<confirmationNumber>` + `Authorization: Bearer <session token>` o `?order=&t=<token enlace>` → 200 `{status: pending|paid|cancelled|not_applicable, orderName, amountMxn:"1234.50", amountCents, qrString?, qrImage?, expiresAt?, payUrl?}` · 401 `unauthorized` · 404 · 400 `bad_order_id` · 503 `qr_unavailable|shopify_unavailable|not_configured`. CORS `*`.
  - `GET /shopify/pay`, `GET /shopify/pay.js` — página hospedada.
  - `POST /shopify/reconcile` — `X-Store-Id: shopify-<subdominio>` + `X-Store-Token` (HMAC de `/orders`) → `{retried:[{orderId,status}], needsReview:[{orderId,reason}]}`.
- **Ítems DynamoDB** (misma tabla, solo Get/Put condicional/Query): `SHOPORDER#<shop>#<orderId>/META` (estado `awaiting_payment|paid|marked|mark_failed|needs_review|cancelled|ignored`), `SHOPCODI#<codiOrderId>/META`, `SHOPSYNC#<shop>/<orderId>`, `SHOPCONF#<shop>#<hash del número de confirmación>/META` (índice para resolver `OrderIdentity`). Órdenes CoDi con `storeId = shopify-<subdominio>`, referencia `SH-<orderId>-<centavos>`.
- **CDK**: contexto `shopify`, `shopify_shop`, `shopify_gateway`, `shopify_api_version`; secreto separado `ShopifySecrets`; env `SHOPIFY_SHOP`, `SHOPIFY_SECRET_ARN`, `SHOPIFY_GATEWAY_MATCH`, `SHOPIFY_API_VERSION` en `ShopifyFn` y `WebhookFn`; WAF excluye `/shopify/webhooks`; métrica `TandaClara/ShopifyNeedsAttention` + alarma; Outputs `ShopifySecretArn`, `ShopifyWebhookUrl`, `ShopifyPaymentUrl`.
- (9 dic, ronda adversaria) Tandas: reclamos condicionales `TANDA#<id>/CLAIM#SLOT#nn` y `CLAIM#PHONE#<sha256>` al unirse (se liberan si falla; un reclamo huérfano de >300 s se puede tomar). `repo.update_contribution` (UpdateItem por campos) en lugar de reescribir la cuota completa; `bump_token_gen` y `set_member_bank_status` atómicos. Nombres de persona con máximo 4 dígitos y de tanda con máximo 6 (`bad_name`). Sin acciones IAM nuevas.
