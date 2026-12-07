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
