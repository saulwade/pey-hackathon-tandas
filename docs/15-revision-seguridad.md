# 15 · Revisión de seguridad independiente (agente G)

Fecha: 2026-12-06 · Base revisada: `main` @ `dc88ba5` (todos los agentes integrados) · Revisor sin contexto previo:
todo lo de abajo se verificó leyendo código y con pruebas, no con los docs.

Pruebas adversas nuevas: `code/backend/tests/test_g_adversarial.py` (47 casos × memoria/moto = 94 ejecuciones).
Antes de los arreglos fallaban 18; después pasan todas.

## Resumen

| # | Sev. | Hallazgo | Archivo:línea (tras el arreglo) | Estado |
|---|---|---|---|---|
| G-1 | **Alta** | Secretos "fail-open": `APP_SECRET`/`PEY_WEBHOOK_SECRET` vacíos o con el marcador público `CAMBIAR` (CDK) se aceptaban | `infra/tanda_stack.py:86`, `tanda_core/webhooks.py:65`, `tanda_core/security.py:24-31`, `handlers/wiring.py:33-60`, `handlers/api.py:116-120`, `orders_core/service.py:59` | Corregido |
| G-2 | Media | Ruteo del webhook por `b"orderId" in cuerpo_crudo`: una tanda llamada "orderId…" (va en `concept`) mandaba sus pagos al módulo de órdenes → `unmatched` | `handlers/webhook.py:27-54` | Corregido |
| G-3 | Media (defensa en profundidad) | `GET /transaction` solo validaba `PAID` + monto, no que el tx fuera de **esa** cuota/orden | `tanda_core/service.py:488,509`, `orders_core/service.py:310`, `tanda_core/peyfields.py` (`tx_external_metadata`) | Corregido y verificado en producción (7 dic): `payableId` = id del QR |
| G-4 | Media | Sin `PEY_API_KEY` (`pey=None`) el webhook de tanda acreditaba sin confirmar con la API | `tanda_core/service.py:476-480` | Corregido |
| G-5 | Baja | Reintentos del mismo webhook con monto distinto duplicaban el evento público `payment_mismatch` | `tanda_core/service.py:466` | Corregido |
| G-6 | Baja | `_path_id` no rechazaba `.`/`..` (`quote()` no codifica puntos) → `/transaction/..` | `tanda_core/pey_client.py:151` | Corregido |
| G-7 | Media | Token de miembro vence a los 90 días y no hay recuperación: una tanda mensual de 4+ meses deja fuera a quien no abra la app entre el día 75 y el 90 | `tanda_core/service.py` (`member_token_ttl`, `recover_member_access`), `handlers/api.py` (`/slots/{n}/recover`), `web/app.js` (`AccessView`) | Corregido (7 dic) |
| G-8 | Media | Sin WAF ni límite por IP en GET públicos; el throttle de API Gateway (20 rps/40 ráfaga) es **compartido**: un solo cliente puede agotar el API para todos | `infra/tanda_stack.py` (`ApiWaf`) | Corregido (7 dic): WAF con límite por IP |
| G-9 | Baja | Quien tenga el enlace puede ocupar lugares (límite 40/10 min por tanda); no hay expulsar integrante. El organizador es el primer miembro que se une | `tanda_core/service.py:223`, `handlers/api.py` (`join_tanda`) | Aceptado para el demo (documentar) |
| G-10 | Baja | El receptor puede `dispute` una ronda `collecting` y la congela sin flujo de resolución | `tanda_core/service.py:564` | Aceptado (producto) |
| G-11 | Baja | `double_payment` y `mismatch` se registran con solo el webhook firmado (sin `GET /transaction`); no acreditan dinero, solo eventos | `tanda_core/service.py:429,467` | Aceptado |
| G-12 | Baja | Token de tienda = HMAC estático sin expiración ni rotación individual (rotar = cambiar `APP_SECRET` e invalidar todo) | `orders_core/service.py:55` | Aceptado (documentado en docs/06) |
| G-13 | Baja | CSP solo por `<meta>`; `connect-src 'self' https:` es amplio; CloudFront usa `SECURITY_HEADERS` (sin CSP) | `code/web/index.html:10`, `infra/tanda_stack.py:200` | Corregido (7 dic): CSP como cabecera en CloudFront |
| G-14 | Info | CI usa `shivammathur/setup-php@v2` por etiqueta (no por SHA) | `.github/workflows/ci.yml` | Corregido (todas las actions por SHA, Node 24) |
| G-15 | Info | Historial git: autor con correo personal en los metadatos de commit (no es secreto, pero será público si el repo lo es) | `git log` | Mitigado: commits nuevos con correo `noreply` de GitHub; el historial viejo no se reescribió |

### Cierre de pendientes (7 dic 2026)

**G-7.** La vigencia del token ya no es fija: `member_token_ttl` = toda la tanda + 30 días (mínimo 90, tope 420; una
mensual de 12 da 402 días). Y si alguien pierde el acceso (cambió de cel, borró datos), quien organiza toca
"Reenviar acceso" en Integrantes: `POST /tandas/{id}/slots/{n}/recover` (solo organizador, 20/h por tanda) sube la
generación de ese integrante (el token viejo muere) y devuelve uno nuevo. El front arma un link
`#/t/<id>/acceso?m=&k=&s=&e=` (el token va en el `#`, no viaja al servidor), lo guarda y lo borra de la URL con
`location.replace`. Si quien organiza abre por error el link en su propio cel, no pierde su acceso. Tests:
`test_b_security.py` (3 nuevos) + paso nuevo en el e2e de Playwright (móvil y escritorio).

**G-8.** WAFv2 regional asociado al stage: regla rate-based por IP (1000 peticiones / 5 min, bloquea), excluye
`/webhooks/pey` (lo protege la firma y Pey reintenta). Generoso a propósito por el CGNAT de los operadores móviles.
`-c waf=false` lo omite; `-c waf_ip_limit=N` lo ajusta. Costo ~US$6/mes (ver docs/06 §8). Tests de síntesis.

**G-13.** Con `web=true`, CloudFront usa una `ResponseHeadersPolicy` propia: CSP con `connect-src 'self'
https://<api-id>.execute-api.<región>.amazonaws.com` (ya no "cualquier https"), `frame-ancestors 'none'`,
`upgrade-insecure-requests`, HSTS 1 año, `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`. El
`<meta>` de `index.html` se queda para desarrollo local; el navegador aplica ambas políticas (la intersección).

### Detalle de los corregidos

**G-1 (Alta).** El stack CDK crea el secreto con `"CAMBIAR"` en los tres valores y ese texto está en el repo. Si se
desplegaba sin cargar secretos (o se cargaban mal):
- con `APP_SECRET="CAMBIAR"` cualquiera podía firmar `v1.<exp>.<gen>.<HMAC>` para cualquier miembro (cobrar, confirmar
  "recibí", disputar, iniciar) y `X-Store-Token` para cualquier tienda (IDOR total en `/orders`);
- con `PEY_WEBHOOK_SECRET=""` la llave HMAC era `b""` (`webhooks._key`) y cualquiera firmaba webhooks válidos; con
  `"CAMBIAR"` la llave era `b"CAMBIAR"`. `GET /transaction` seguía siendo barrera para acreditar, pero no para
  `mismatch`/`double_payment` ni para `bank.account.updated`.

Arreglo: `webhooks.verify` exige `whsec_` + llave ≥ 16 bytes; `security.app_secret_ok` (≥ 12 caracteres y fuera de
una lista de marcadores) protege `make_member_token`, `check_member_token` y `check_store`; el cargador de producción
exige `APP_SECRET` ≥ 24 y deja en `""` lo inválido (log `secret_not_configured`, sin el valor); la API responde
**503 `server_misconfigured`** en rutas que usan tokens. Pruebas: `test_empty_or_placeholder_webhook_secret_is_never_accepted`,
`test_placeholder_secrets_from_env_fail_closed`, `test_placeholder_app_secret_cannot_mint_or_accept_tokens`.

**G-2.** El cuerpo de `codi.qr.payment_received` trae `concept = "Tanda <nombre>"`; el nombre de la tanda lo escribe
el usuario y la validación permite "orderId". Resultado: el webhook iba a `OrdersService`, devolvía `unmatched` (200)
y el pago solo aparecía con la conciliación horaria. Ahora se rutea por `metadata.externalMetadata.orderId` (y sin
`tandaId`) del JSON. Parsear sin verificar es seguro: ambos servicios verifican la firma antes de usar nada. Un
`orderId` inyectado en otros campos no toca órdenes. Pruebas: `test_tanda_named_orderid_is_not_misrouted`,
`test_injected_orderid_cannot_hijack_order`.

**G-3.** Con un `whsec_` filtrado, un atacante podía reenviar el `transactionId` real (PAID, mismo monto) de otra
cuota u orden todavía no acreditada y marcarlo en la cuota equivocada (el `claim_transaction` solo impide el segundo
uso). Ahora, si `GET /transaction` trae `metadata.externalMetadata`, debe coincidir (`tandaId`/`round`/`memberId`, o
`orderId`, y no mezclar tanda con orden). Si Pey no devuelve metadata en esa respuesta se acepta como antes: la forma
exacta **no está verificada** contra Pey real (ver pendientes). Pruebas: `test_transaction_metadata_must_match_contribution`,
`test_order_transaction_metadata_must_match_order`.

**G-4.** `_apply_payment` hacía la confirmación solo `if self.verify_with_api and self.pey is not None`. Sin
`PEY_API_KEY` el webhook bastaba. Ahora devuelve `not_confirmed` y loguea `webhook_unverifiable` (órdenes ya lo hacía).

**G-5 / G-6.** Ver tabla; pruebas `test_amount_mismatch_never_credits_and_retries_do_not_duplicate_events`,
`test_pey_client_rejects_dot_segments`.

## Lo que se intentó romper y resistió (sin cambios)

- **Firma**: secreto distinto, cuerpo modificado tras firmar, timestamp ±5 min+5 s, sin headers, esquema `v2`, firma
  truncada o vacía → 401/`WebhookVerificationError`; varias firmas con una válida (rotación) → se acepta.
- **Idempotencia**: el mismo webhook 4 veces → 1 acreditación y 1 evento; mismo `transactionId` para dos cuotas →
  `duplicate_other`; el mismo tx para una cuota y una orden → la orden queda `pending`.
- **Confirmación con la API**: tx `PENDING`, de otro monto o con status raro → `not_confirmed`.
- **Metadata** apuntando a tanda inexistente, `../../etc`, ronda no numérica/inexistente, `memberId` con `#`, sin
  metadata, o al receptor de la ronda → `unmatched`, nada se escribe.
- **Pago tardío** (QR vencido / fuera de gracia) → se registra pagado con `onTime=false` (el dinero ya llegó).
- **Auth / IDOR**: token de la tanda A en la B (con id de A o de B), token de un miembro con el id de otro, rotar el
  token de otro → 401; confirmar/disputar quien no recibe → 403 `not_recipient`; tienda 2 leyendo orden de tienda 1 →
  404, con `X-Store-Id` cambiado → 401, el reporte de la tienda 2 no la lista; misma referencia en dos tiendas → órdenes
  distintas. Fuerza bruta de tokens → 429. Comparaciones con `hmac.compare_digest`/`hash_equals`. Ids con entropía
  de 40-48 bits y regex `[A-Za-z0-9_-]{1,64}` en todas las rutas y en la metadata del webhook.
- **Cuerpos raros**: >16 KB → 413; JSON anidado 8000 niveles, `NaN`, no-objeto, surrogates → 400; webhook >256 KB →
  413, no-JSON firmado → 400, arreglo firmado → `ignored`.
- **Path traversal**: `/tandas/..`, `%2e%2e`, ids de 65 caracteres, `/orders/../../x` → 401/404.
- **PII**: ledger y eventos sin teléfonos, CLABEs (incluida `metadata.clabe` del pagador), tokens, `memberId`,
  `bankAccountId` ni apellidos; los logs del flujo completo tampoco; errores 400 no devuelven el valor recibido.
- **XSS front** (`code/web/app.js`): cero `innerHTML`; todo por `createElement`/`textContent`; `href` filtrado
  (`#`/`http(s)`); `?api=` solo en hosts locales; CSP sin `unsafe-inline`.
- **Plugin WooCommerce**: salida escapada (`esc_html`/`esc_attr`/`wp_kses_post`), AJAX con nonce + order key
  (`hash_equals`) + dueño, `api_base` solo https y sin credenciales, acreditación solo si `orderId`, `amountCents` y
  `MXN` coinciden exactamente; candado `add_option` contra doble `payment_complete`.
- **Mock servers** (`code/web/dev/mock_server.py`, `bounty-woocommerce/dev/backend_sim.py`): escuchan en
  `127.0.0.1`, secretos efímeros en memoria; `/dev/pay` sin auth es aceptable solo en local.
- **Infra**: IAM sin comodines (sin `Scan`/`DeleteItem`), `secret.grant_read` acotado; S3 privado + OAC + TLS;
  tabla con PITR y `RETAIN`; CORS `*` es aceptable porque la auth va en headers (no cookies).
- **Secretos en el árbol y en `git log -p --all`**: no hay llaves de Pey, `whsec_` reales, `APP_SECRET`, tokens ni
  `.env`. Solo datos sintéticos: CLABE de prueba publicada `012180015826225713`, CLABEs generadas, teléfonos
  `55xxxxxxxx` de prueba, `whsec_QUJD` de un test de enmascarado. `.gitignore` cubre `.env*`. El zip del plugin solo
  trae el código del plugin.

## Pruebas corridas

| Comando | Resultado |
|---|---|
| `cd code/backend && python -m pytest -q` (antes) | 332 passed, 1 skipped |
| `python -m pytest -q tests/test_g_adversarial.py` (antes de arreglar) | 18 failed, 76 passed |
| `cd code/backend && python -m pytest -q` (después) | **426 passed, 1 skipped** |
| `php code/bounty-woocommerce/tests/run.php` | 48 pruebas, 0 fallas |
| `php -l` de los 7 `.php` | sin errores |
| `python code/web/dev/e2e_test.py --only mobile` (Playwright, mock con backend real) | OK: flujo completo, QR decodificado, rotación de token OK (capturas regeneradas y descartadas) |

Ajuste a un test de B: `test_b_security.py::test_token_unit_tamper_and_cross_tanda` usaba el secreto `"otro"` (4
caracteres); ahora cae en el piso de `app_secret_ok` y el motivo sería `malformed`. Se cambió a `"otro-secreto-largo"`
para conservar lo que prueba (secreto distinto → `bad_signature`).

## Pendientes que requieren a un humano

1. **Antes del deploy**: cargar los tres secretos reales (deploy.sh). Con G-1, si queda `CAMBIAR` la API responde 503
   y los webhooks 401 (alarma `WebhookRejectedAlarm`) en vez de quedar abierta.
2. **Verificar con Pey real** (smoke de $0.01) si `GET /transaction/{id}` devuelve `metadata.externalMetadata`. Si sí,
   G-3 queda activo; si no, considerar validar `payableId` contra `qr_id` de la cuota (solo para QR; las push tienen
   otro id).
3. G-7: recuperación de acceso (OTP por SMS/WhatsApp o "reemitir token" por el organizador) antes de tandas largas.
4. G-8: WAF con regla rate-based por IP o usage plan; hoy un cliente puede consumir el throttle de todos.
5. G-14: fijar `shivammathur/setup-php` (y las `actions/*`) por SHA.
6. G-13: CSP como header en CloudFront con `connect-src` al dominio exacto del API.

### Verificación con Pey real (7 dic 2026)
Pago real de $0.01 a un QR: `GET /transaction/{id}` devolvió `status: PAID`, `payableType: "API_CODI_QR"`,
`payableId` = id del QR, `paymentMethod: "CODI"` y `metadata` = `{accountType, bankCode, clabe, description, trackingKey}`
(datos de quien paga, **sin** nuestra `externalMetadata`). Por eso G-3 ahora valida `payableId` contra el QR actual de la
cuota o uno anterior aún pagable (`Contribution.past_qr_ids`, máx. 10) y, en `/orders`, contra el `qr_id` de la orden.
Pagos por push no tienen ese amarre (se identifican por el webhook firmado + monto). Tests: `tests/test_payable.py`.
