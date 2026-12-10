# CoDi con Pey para Shopify

Cobra pedidos de Shopify con **CoDi** (QR de Banxico, pago desde la app del banco, liquidación SPEI en segundos) usando la API de **Pey**. El pedido se marca como **pagado en Shopify automáticamente** cuando Pey confirma el pago.

Entregable del bounty Shopify (Hackatón Pey/CoDi 2026). Todo el backend es **AWS CDK + Lambda (Python) + API Gateway + DynamoDB**, como exigen las bases.

## Qué ve cada quien
- **Cliente**: en el checkout elige "CoDi (pago con QR desde tu banco)". En la página de **gracias** (y después en **estado del pedido**, enlazada desde el correo de confirmación) ve el total, el QR (componente nativo `<s-qr-code>` de Shopify) e instrucciones. Paga desde la app de su banco y el bloque cambia solo a "Pago CoDi recibido". Si compra desde el celular, puede abrir el QR en otra pantalla con un enlace seguro (página hospedada).
- **Tienda**: el pedido pasa de *Pago pendiente* a *Pagado* sin tocar nada (venta por el saldo pendiente creada con `orderMarkAsPaid`). El dinero llega directo a la cuenta Pey de la tienda: nadie más lo custodia.

## Arquitectura
```
Cliente ─ checkout Shopify (método manual "CoDi…") ─▶ pedido "pending"
Shopify ─ webhook orders/create (HMAC) ─────────────▶ POST /shopify/webhooks ─▶ ShopifyFn
                                                         └─ OrdersService.create_order(monto exacto en centavos,
                                                            ref "SH-<pedido>-<centavos>") ─▶ Pey POST /codi/qr
Extensión (gracias / estado) ─ session token + nº de confirmación ─▶ GET /shopify/payment ─▶ QR vigente o nuevo
Banco del cliente ─ paga ─▶ Pey ─ webhook firmado ─▶ POST /webhooks/pey ─▶ WebhookFn
      OrdersService: verifica firma (cuerpo crudo) ▶ GET /transaction/{id} (PAID, monto exacto, payableId = QR)
      └─▶ shopify_core.sync_paid: relee el pedido (no cancelado, MXN, saldo == monto) ▶ orderMarkAsPaid
          falla ▶ SHOPSYNC# + evento shopify_mark_failed + alarma ▶ POST /shopify/reconcile reintenta
```
| Pieza | Ruta |
|---|---|
| Lógica Shopify (stdlib + boto3) | `code/backend/shopify_core/` (`security.py` HMAC/JWT/enlace, `admin.py` GraphQL Admin, `service.py` flujo) |
| Lambda y rutas `/shopify/*` | `code/backend/handlers/shopify_api.py` (+ gancho de 3 líneas en `handlers/webhook.py`) |
| Infra (opcional) | `code/backend/infra/tanda_stack.py`, contexto `-c shopify=true` |
| App de Shopify (CLI) | `code/bounty-shopify/app/` (`shopify.app.toml` + extensión `extensions/codi-qr`) |
| Prueba sin tienda | `code/bounty-shopify/dev/send_test_webhook.py` |
| Pruebas | `code/backend/tests/test_shopify.py` (58, memoria + DynamoDB/moto) y `tests/test_infra.py` (síntesis con Shopify) |

Reutiliza el módulo de órdenes ya probado contra Pey real (`orders_core`, el mismo del plugin de WooCommerce): idempotencia por referencia, nunca reintenta un POST a Pey, confirma cada pago con `GET /transaction/{id}`, amarre por `payableId`, expiración (1 h) y `paid_late`.

### Por qué así (y no una "app de pagos")
Las apps de pago de Shopify (Payments Apps API) requieren aprobación de Shopify como socio de pagos. El camino que cualquier tienda puede usar hoy es: **método de pago manual** + **app del Dev Dashboard** (webhooks + Admin API) + **extensión de UI** en gracias/estado del pedido. Limitación honesta: el cliente ve el QR **después** de confirmar el pedido (no dentro del paso de pago), igual que con transferencia o pago en OXXO.

## Seguridad
- **Webhooks Shopify**: HMAC-SHA256 base64 del **cuerpo crudo** con el client secret, comparación en tiempo constante; tienda distinta → ignorado. Tope 512 KB.
- **Idempotencia**: registro por pedido con `PutItem` condicional (Shopify reintenta hasta 8 veces en 4 h); la orden CoDi se reutiliza por referencia (no hay segundo QR); `orderMarkAsPaid` solo tras releer el pedido (si ya está `PAID` no se repite).
- **Dinero**: solo MXN (moneda de la tienda **y** de presentación; otra moneda → se ignora y se registra `shopify_order_ignored reason=currency`). Monto exacto en centavos (`"1234.50"` → 123450, sin flotantes). Se marca pagado solo si el **saldo pendiente actual == monto cobrado**; si el pedido se editó o canceló → `needs_review` (nunca se marca otro monto ni se ignora dinero real).
- **QR del cliente**: el endpoint exige el **session token** de Shopify (JWT HS256: firma, `aud` = client id, `dest` = tienda, `exp`/`nbf`) **y** el **número de confirmación** del pedido (aleatorio, solo lo ve quien compró; se guarda como SHA-256). Los ids de pedido son secuenciales: sin ese número no se puede enumerar. La página hospedada usa un token HMAC por pedido (128 bits) que solo entrega el endpoint autenticado.
- **Secretos**: secreto **separado** `ShopifySecrets` en Secrets Manager (`SHOPIFY_CLIENT_ID`, `SHOPIFY_CLIENT_SECRET`, opcional `SHOPIFY_ADMIN_TOKEN`); solo `ShopifyFn` y `WebhookFn` lo leen. El access token de la Admin API se obtiene con *client credentials* (vence en 24 h), vive solo en memoria del Lambda y nunca se loguea. Marcadores (`CAMBIAR`) → vacío (fail-closed).
- **Sin datos personales**: del pedido solo se guardan id, nombre (#1001), monto y estado; nada de correo, nombre o dirección del cliente. Los logs pasan por el enmascarado de `tanda_core.logs`.
- **IAM mínimo** sin comodines ni `Scan`/`DeleteItem`; WAF por IP excluye los webhooks firmados; CORS `*` solo porque Shopify lo exige a las extensiones (la auth va en el header, no en cookies).
- **Página hospedada**: CSP sin `unsafe-inline` (`script-src 'self'`, estilo por hash), `frame-ancestors 'none'`, `no-referrer`, JS solo con `textContent`.

## Instalación paso a paso (tienda de desarrollo)
Requisitos: cuenta de Shopify Partners/Dev Dashboard, Node 22+, Shopify CLI 3.85+ (`npm i -g @shopify/cli`), Python 3.12, AWS CLI con credenciales, y una cuenta Pey con API key y secreto de webhook (`whsec_`).

1. **Backend en AWS** (desde `code/backend/infra`):
   ```bash
   cdk deploy -c shopify=true -c shopify_shop=TU-TIENDA.myshopify.com
   ```
   Anota los Outputs `ApiUrl`, `WebhookUrl` (Pey), `SecretArn`, `ShopifySecretArn`, `ShopifyWebhookUrl`, `ShopifyPaymentUrl`. Carga los secretos de Pey como en `docs/06` (`make secrets`).
2. **Tienda de desarrollo**: en el Dev Dashboard → *Dev stores* → crear (o `shopify store create dev --demo-data`). Debe estar en la **misma organización** que la app (requisito del *client credentials grant*). Moneda de la tienda: **MXN** (*Configuración → Detalles de la tienda*).
3. **Método de pago manual**: *Configuración → Pagos → Métodos de pago manuales → Crear método de pago personalizado* → nombre **"CoDi (pago con QR desde tu banco)"** e instrucciones "Verás el código QR en la siguiente página y en el correo de confirmación". El backend reconoce el método si su nombre contiene `codi` (cambia con `-c shopify_gateway=...`).
4. **App**: en `code/bounty-shopify/app`:
   ```bash
   npm install
   shopify app config link          # crea/elige la app en el Dev Dashboard y escribe client_id
   ```
   Reemplaza `REEMPLAZA_API_ID` en `shopify.app.toml` con el id de tu API (de `ApiUrl`). Luego:
   ```bash
   shopify app deploy               # publica scopes, webhooks y la extensión codi-qr
   ```
5. **Accesos en el Dev Dashboard** (*Apps → tu app → Settings → Access requests*): **Network access** → *Enable* (aprobación automática); **Protected customer data** → seleccionar *Customer data* (nivel 1; los webhooks de pedidos lo requieren; no pedimos nombre/correo/teléfono/dirección).
6. **Instalar** la app en la tienda de desarrollo desde el Dev Dashboard (*Install app*), aceptando `read_orders,write_orders`.
7. **Secreto de Shopify en AWS** (Dev Dashboard → *Settings → Credentials*): guarda client id y client secret sin pegarlos en chats ni archivos:
   ```bash
   read -rs CID && read -rs CSECRET
   aws secretsmanager put-secret-value --secret-id "$SHOPIFY_SECRET_ARN" \
     --secret-string "$(jq -n --arg a "$CID" --arg b "$CSECRET" '{SHOPIFY_CLIENT_ID:$a,SHOPIFY_CLIENT_SECRET:$b,SHOPIFY_ADMIN_TOKEN:""}')"
   unset CID CSECRET
   ```
   Para que los Lambdas lean el secreto nuevo, fuerza arranque en frío (como en `docs/06`: actualizar una variable de entorno de `ShopifyFn` y `WebhookFn`, o redeploy).
8. **Colocar el bloque**: *Configuración → Checkout → Personalizar* → página **Gracias** → *Agregar bloque de app* → "Pago CoDi (QR)" → en sus ajustes pega `ShopifyPaymentUrl`. Repite en la página **Estado del pedido**. Guarda.
9. **Correo de confirmación** (opcional, recomendado): *Configuración → Notificaciones → Confirmación de pedido* → agrega "Paga tu pedido con CoDi aquí: `{{ order.order_status_url }}`" (abre la página de estado con el QR).
10. **Webhook de Pey**: registra `WebhookUrl` (`/webhooks/pey`) en Pey (si ya lo tienes para Tanda Clara, es el mismo).
11. **Prueba**: compra con monto mínimo eligiendo CoDi → verás el QR en la página de gracias → paga desde tu banco (dinero real, no hay sandbox; **lo hace un humano**) → el bloque cambia a "Pago recibido" y el pedido queda *Pagado* en el admin.

Sin tienda, para verificar el despliegue: `set -a; . code/bounty-shopify/.env; set +a; python3 code/bounty-shopify/dev/send_test_webhook.py --amount 0.01 --yes` (firma un `orders/create` y pide el QR como la extensión).

### Operación
- Pedidos cobrados en CoDi que no se pudieron marcar en Shopify (Shopify caído, pedido editado o cancelado): alarma `ShopifyNeedsAttentionAlarm` y
  ```bash
  curl -X POST -H "X-Store-Id: shopify-TU-TIENDA" -H "X-Store-Token: $TOKEN" "$API/shopify/reconcile"
  ```
  (`TOKEN` = `scripts/make_store_token.py shopify-TU-TIENDA`). Responde `{retried:[...], needsReview:[{orderId, reason}]}`; los de revisión se resuelven a mano en el admin (p. ej. reembolsar por fuera o marcar pagado). Motivos posibles, entre otros: `duplicate_payment` (pagó el QR vencido y el nuevo), `codi_amount_mismatch`, `codi_extra_payment` y pedidos cancelados con pago ya recibido. La página de gracias puede mandar `gid://shopify/OrderIdentity/<n>`: el backend lo acepta como pista y siempre exige el número de confirmación.
- La extensión también reintenta el marcado al consultar (acotado a 8 intentos por pedido).
- Reporte de cobros: `GET /orders?status=paid` con el mismo `X-Store-Id` (contrato `/orders`, `docs/09`).

## Qué se probó y qué NO
Probado (local, 7 dic 2026): `python -m pytest -q` en `code/backend` (memoria y DynamoDB con moto) cubre HMAC, session token (firma, alg `none`, aud, dest, exp/nbf), idempotencia de webhooks, moneda/monto/método, extensión con y sin número de confirmación, webhook tardío (consulta por Admin API), QR vencido → nuevo QR, pago de Pey → `orderMarkAsPaid` una sola vez, monto distinto, pedido editado/cancelado → revisión, Shopify caído → conciliación, tope de intentos, renovación del token ante 401. `cdk synth -c shopify=true` sin credenciales.

**NO probado** (requiere cuenta/humano): una tienda real de Shopify, `shopify app deploy`, el render de la extensión (`<s-qr-code>` con el `qrString` largo de CoDi), si el nombre del método manual aparece tal cual en `payment_gateway_names`, el *client credentials grant* real, y un pago CoDi real de punta a punta con Shopify. Los nombres de campos/APIs se verificaron en shopify.dev (Admin GraphQL 2026-10, extensiones 2026-10) en dic 2026.

## Qué se cede con el bounty
Carpeta `code/bounty-shopify/` (app + extensión + script de prueba + esta guía), `code/backend/shopify_core/`, `code/backend/handlers/shopify_api.py`, `code/backend/tests/test_shopify.py` y, como dependencias, `code/backend/orders_core/` + lo que usa de `code/backend/tanda_core/` (cliente Pey, verificación de webhooks, repo DynamoDB, logs) y la parte `shopify=true` del stack CDK. Cada tienda despliega **su propio** stack con **su propia** API key de Pey: el dinero va directo de quien compra a la tienda, sin intermediarios.
