# 09 · Bounties Shopify y WordPress

## Lo verificado (pey.build/prizes, 2026-12-06)
- **$60,000 MXN + 12 meses del plan MAX**, una persona/equipo ganador por bounty; **puede quedar desierta**.
- Requisitos técnicos (aplican a ser elegible): **AWS CDK** para desplegar todo, **Lambda + API Gateway en Python**, **DynamoDB** (si guardas datos).
- Cierre **15 dic 23:59** (inscripción a bounties en el Portal hasta el cierre de Postulación, mismo día), anuncio **19 dic** (reglas releídas 7 dic).

## Reglas oficiales §15 (hackatonmexico.com/reglas, releídas 7 dic)
- Un bounty **no es un premio ordinario**: el patrocinador (Pey) **compra** el desarrollo. Si ganas, firmas la **cesión de derechos patrimoniales del "Entregable del Bounty"** (el plugin / la app), no del resto del proyecto. Tanda Clara sigue siendo tuya.
- Se puede ganar premio general **y** bounty. Un proyecto puede inscribirse en varios bounties si cada uno tiene un **entregable distinto** (plugin WordPress ≠ app Shopify).
- Inscripción: "en el Portal, por Proyecto, hasta el cierre de Postulación" (15 dic 23:59). **El portal (7 dic) no tiene ningún campo de bounty** (Editar = título y descripción; Enviar = producto, demo, instrucciones).
- El patrocinador debía publicar el "Reto" (especificación + criterios) a más tardar el 30 nov en el Documento de Premios. **Lo único publicado (pey.build/prizes) son los requisitos técnicos** (CDK, Lambda + API Gateway en Python, DynamoDB) y "puede quedar desierto si ningún proyecto cumple los estándares".
- Validación: Pey puede pedir código, repos y demos adicionales; decisión definitiva. Renuncia posible sin penalidad antes de firmar.
- Pago: 30 días tras firmar la cesión y entregar código, docs, activos e instrucciones (y transferir el repo si aplica).

## Respuesta de Pey sobre inscripción (Ramón Orraca, 9 dic 2026)
1. "Solo deben entregar el proyecto y en la **descripción** poner que es para el bounty." No hay inscripción aparte en el portal.
2. Lo demás está en las reglas (hackatonmexico.com/reglas). No hay criterios extra publicados.

## Lo NO especificado
Qué debe hacer exactamente el proyecto de cada bounty, entregables y criterios ("los estándares"). Tampoco se dice si un mismo proyecto puede ganar premio general + bounty. **Pregunta al organizador.**

## Qué hay en el repo
| Pieza | Ruta | Estado |
|---|---|---|
| Backend de órdenes (QR CoDi, estado, webhook firmado, conciliación, expiración, reporte, auth por tienda) | `code/backend/orders_core/`, `handlers/orders_api.py`, ruteo en `handlers/webhook.py` | **Probado** con pytest en memoria y DynamoDB (moto): `tests/test_orders.py` + `tests/test_orders_v2.py`. Mismo stack CDK que Tanda Clara (cumple requisitos técnicos) |
| **Plugin WordPress/WooCommerce** | `code/bounty-woocommerce/pey-codi-gateway/` (+ `pey-codi-gateway.zip` instalable) | **Probado en WordPress 7.1.5 + WooCommerce 11.3.1 reales (Docker local)** contra el backend simulado: 18/18 verificaciones E2E (v0.3.0, 7 dic). Pruebas PHP de lógica pura: 54/54. En WordPress Playground: la tienda arma sola y el `POST /orders` llega al API de AWS (verificado con token falso → 401). **Falta un cobro real desde Playground** (ver `code/bounty-woocommerce/DEMO.md`) |
| Backend simulado + entorno local | `code/bounty-woocommerce/dev/` (`backend_sim.py`, `docker-compose.yml`, `setup_wp.sh`, `e2e_playwright.py`) | Usa el código real del Lambda (`handlers/api.py` → `orders_api` → `OrdersService` + `InMemoryRepo`) con un FakePey. Nunca llama a Pey |
| Capturas | `code/bounty-woocommerce/screenshots/` | Generadas por `e2e_playwright.py` (+ `09-movil-qr.png`, iPhone 13) |
| **Tienda pública (jurado)** | `code/bounty-woocommerce/playground/` (`build_blueprint.py`, `setup.php`, `demo-mu-plugin.php`) + `DEMO.md` | Blueprint de WordPress Playground: WooCommerce + plugin desde GitHub, MXN, 3 productos de $1 o menos, pasarela contra AWS |
| **Shopify** | `code/bounty-shopify/` (app + extensión), `code/backend/shopify_core/`, `handlers/shopify_api.py` | **Construido y probado con pytest** (58 pruebas + síntesis CDK con `-c shopify=true`). **No probado** en una tienda real (requiere cuenta). Ver sección "Bounty Shopify" |

## Contrato `/orders` (auth: `X-Store-Id` + `X-Store-Token` = HMAC(APP_SECRET, "store:<id>"))
```
POST /orders {amountMxn: number|"123.45" (máx. 2 decimales, >0, ≤ 50,000), reference: [A-Za-z0-9._:#/-]{1,60}, description?: str≤120}
  201 orden nueva | 200 orden reutilizada (misma tienda+referencia+monto, aún vigente; trae "reused": true)
  409 reference_conflict (misma referencia, otro monto) | 409 order_in_progress | 400 bad_amount/bad_reference/bad_description/bad_body
  502 pey_charge_failed | 502 pey_unknown_outcome
  cuerpo: {orderId, reference, status, amountMxn, amountCents, currency:"MXN", createdAt, expiresAt, paidAt, trackingKey,
           anomalies:[{kind, amountCents, paidAt}], qrId, qrString, qrImage, expiresInSeconds[, reused]}
GET /orders/{id}  -> mismo cuerpo sin qr*; 404 si no existe o es de otra tienda. Concilia con Pey si está pending/expired.
GET /orders?status=pending|paid|expired|paid_late&from=&to=&limit=1..100&cursor=
  -> {orders:[{orderId, reference, status, amountMxn, amountCents, createdAt, paidAt}], count, nextCursor|null}
  from/to: epoch en segundos o fecha ISO (YYYY-MM-DD en UTC; `to` incluye todo el día). Más recientes primero.
```
Estados: `pending` → `paid` (pago confirmado con `GET /transaction` por el monto exacto, con fecha de pago dentro de la vigencia + 120 s) · `expired` (venció sin pago) · `paid_late` (pago **real** confirmado por Pey pero con fecha posterior a la vigencia; solo por conciliación o webhook verificado). Un QR puede pagarse varias veces mientras está vigente: la orden se acredita **una vez**; pagos extra o por otro monto confirmados por Pey quedan en `anomalies` (`extra_payment` / `amount_mismatch`) y en el log (`order_anomaly`) para revisión. No hay reembolsos.

Diseño en DynamoDB (misma tabla, sin Scan ni DeleteItem; solo GetItem/Query/PutItem condicional):
`ORDER#<oid>/META` (orden) · `STORE#<storeId>/ORDER#<ts:012d>#<oid>` (índice por tienda; se reescribe en cada transición) · `STOREREF#<storeId>#<ref>/META` (candado de idempotencia; al fallar Pey se marca `released`, no se borra). El filtro por estado se aplica después de la Query (en el índice, una orden `pending` vencida se muestra como `expired` aunque la transición persistente ocurre al consultarla).

Reintentos: solo GETs (`get_transaction`, `list_qr_transactions` con `nextToken`, máx. 5 páginas) con backoff exponencial acotado (2 intentos en el servicio; PeyClient ya reintenta GETs internamente). Los POST a Pey **nunca** se reintentan: si `create_qr` falla o queda en estado desconocido, se libera el candado y el plugin puede pedir un QR nuevo (sin QR entregado nadie puede pagar el anterior).

## Seguridad del plugin (v0.2.0)
- Sondeo por `admin-ajax` con **nonce** + **order key** (`hash_equals`) + método de pago; si el pedido es de un cliente registrado, solo ese cliente (o quien pueda `edit_shop_orders`). Pedido ajeno/clave mala/nonce malo → 403 (verificado E2E).
- **Solo marca pagado** si el backend responde `paid`/`paid_late` para la misma `orderId` guardada, con `amountCents` == total del pedido en centavos, `amountMxn` coherente y `currency` == `MXN`. Cualquier inconsistencia → no se marca nada y se registra en el log de WooCommerce (`pey-codi`).
- **Idempotencia**: candado `add_option` (INSERT único) + relectura del pedido antes de `payment_complete`; una sola nota de pago aunque haya sondeos simultáneos (verificado E2E). Referencia al backend = `WC-<pedido>-<centavos>` (si el cliente cambia el carrito, WooCommerce reutiliza el pedido con otro total → otra referencia).
- **Token de tienda**: campo de solo escritura (nunca se imprime en el HTML; vacío = conservar), validado como 64 hex; alternativamente constante `PEY_CODI_STORE_TOKEN` en `wp-config.php`. Verificado E2E que no aparece ni en ajustes ni en páginas del cliente.
- Ajustes validados: URL https obligatoria (http solo con "modo desarrollo" hacia `localhost`/`127.0.0.1`/`host.docker.internal`; sin usuario/contraseña/query), Store ID con el mismo patrón del backend.
- `wp_remote_request` con timeout 15 s, sin redirecciones, TLS verificado; errores → mensaje genérico al cliente y log sin secretos.
- Escapes `esc_html`/`esc_attr`/`wp_kses_post`; la imagen QR solo se pinta si es PNG base64 válido; JS usa `textContent`.
- **HPOS** y **checkout de bloques** declarados compatibles; todo vía `WC_Order` (`get_meta`/`update_meta_data`), sin post meta directo. Probado con HPOS activo (WooCommerce 11) y con el checkout de bloques por defecto.
- i18n (`pey-codi-gateway`, textos fuente en español de México). `uninstall.php` borra ajustes (incluye token), candados y transients; conserva metadatos de pedidos (historial). `readme.txt` de WordPress.
- QR vencido: el cliente ve "Generar un QR nuevo" (AJAX con el mismo nonce/permisos) → el backend crea otra orden para la misma referencia.
- Pago tardío (`paid_late`): si el pedido sigue pendiente se completa con nota "después de la vigencia"; si ya estaba cancelado pasa a "En espera" para revisar inventario.

## Cómo probarlo en local (reproducible, ~5 min)
Requisitos: Docker Desktop, Python 3.11+, (opcional) PHP para `tests/run.php`.
```bash
# 1) Backend simulado (APP_SECRET aleatorio, NO se guarda en git)
export APP_SECRET=$(python3 -c 'import secrets;print(secrets.token_hex(32))')
python3 code/bounty-woocommerce/dev/backend_sim.py --port 8787 &      # escucha en 127.0.0.1

# 2) WordPress + WooCommerce + plugin montado (docker compose; imágenes oficiales wordpress, mariadb, wordpress:cli)
bash code/bounty-woocommerce/dev/setup_wp.sh
#   - actualiza WP (WooCommerce 11 exige WP ≥ 7.0), instala WooCommerce, activa el plugin, moneda MXN,
#     crea "Taza CoDi" ($149.50), página "Pago clásico" con [woocommerce_checkout] y configura la pasarela
#     (API http://host.docker.internal:8787, tienda-demo, token = make_store_token.py, modo desarrollo).
#   - admin: usuario "admin", contraseña aleatoria en code/bounty-woocommerce/dev/.wp-admin-pass (ignorada por git)
#   Tienda: http://localhost:8889

# 3) Pago simulado a mano: haz un pedido con "Pagar con CoDi", copia el orderId del backend y:
curl -X POST http://127.0.0.1:8787/dev/pay/<orderId>              # pago correcto (webhook firmado por la ruta real)
curl -X POST "http://127.0.0.1:8787/dev/pay/<orderId>?amount=1"   # monto distinto -> no acredita
curl -X POST "http://127.0.0.1:8787/dev/pay/<orderId>?late=1"     # pago tardío -> paid_late
curl -X POST http://127.0.0.1:8787/dev/expire/<orderId>           # vence el QR
curl http://127.0.0.1:8787/dev/orders                             # depuración

# 4) E2E automático con capturas (Playwright/Chromium)
pip install playwright && python -m playwright install chromium
python code/bounty-woocommerce/dev/e2e_playwright.py                # 18 verificaciones, capturas en code/bounty-woocommerce/screenshots/

# 5) Pruebas
php code/bounty-woocommerce/tests/run.php                           # lógica pura del plugin (48)
cd code/backend && python -m pytest -q                              # backend (memoria + moto)

# 6) Apagar
docker compose -f code/bounty-woocommerce/dev/docker-compose.yml down -v   # -v borra BD y WP
kill %1                                                                    # backend simulado
```
Regenerar el zip: `cd code/bounty-woocommerce && rm -f pey-codi-gateway.zip && zip -qr pey-codi-gateway.zip pey-codi-gateway -x '*.DS_Store'`.

## Contra el backend desplegado (AWS)
1. `cdk deploy` (doc 06) y anota `ApiUrl`. El `APP_SECRET` vive en Secrets Manager.
2. Token: `APP_SECRET=<el de Secrets Manager> python3 code/backend/scripts/make_store_token.py mi-tienda` (no lo pegues en chats ni en git).
3. WordPress real (moneda MXN) → Plugins → Subir → `pey-codi-gateway.zip` → Activar → WooCommerce → Ajustes → Pagos → CoDi (Pey): URL https, ID de tienda, token. **Modo desarrollo apagado.** O define `PEY_CODI_STORE_TOKEN` en `wp-config.php`.
4. Registra en Pey el webhook a `https://<ApiUrl>/webhooks/pey` (si no, el sondeo concilia con `GET /transaction/codi/qr/{id}` igual).
5. Pedido de prueba con el monto mínimo y paga el QR desde tu banco (no hay sandbox; el dinero no se devuelve: **lo hace un humano**).
6. Reporte: `curl -H "X-Store-Id: mi-tienda" -H "X-Store-Token: $TOKEN" "$API/orders?status=paid&from=2026-12-01"`.

## Qué se probó y qué NO
Probado (2026-12-06, local):
- WordPress 7.1.5 + WooCommerce 11.3.1 (HPOS activo) en Docker; plugin activado sin warnings PHP en el log de Apache.
- Ajustes: token no aparece en el HTML; guardar con token vacío lo conserva; URL http no local rechazada.
- Checkout **clásico** y de **bloques** → página order-pay con QR; sondeo → `processing`; una sola nota de pago; sondeos posteriores no duplican.
- Rechazos: order key incorrecta, nonce incorrecto, pedido ajeno → 403; pago por monto distinto → el pedido sigue `pending`.
- QR vencido → botón "Generar un QR nuevo" → nueva orden en el backend → pago → confirmado.
- Pago tardío (`paid_late`) → pedido completado con nota de revisión.
- `uninstall.php` (ejecutado dentro de WP): borra ajustes, candados y transients.
- `php -l` en todos los PHP (PHP 8.6 local; CI usa 8.2) y 48 pruebas de lógica pura.

NO probado:
- **Pey real** (no hay sandbox) ni el **backend desplegado en AWS** (API Gateway real, Secrets Manager, DynamoDB real); solo moto.
- Instalación desde el `.zip` subido por la UI (en local el plugin va montado; el zip contiene los mismos archivos).
- Traducciones compiladas (`.mo`): los textos fuente ya están en español; no hay `.pot` generado.
- Multisitio, PHP 7.4 real, temas distintos a Twenty Twenty-Five, correos (el contenedor no tiene `mail`).
- Pedidos que se cancelan por "mantener inventario" de WooCommerce mientras el QR sigue vigente (la vigencia del QR es 1 h; ajusta "Mantener inventario (minutos)" ≥ 60).
- Reembolsos: no soportados.

## Recomendación de tiempo
Prioridad 1: Tanda Clara. Bounty WordPress: lo que falta es humano — desplegar, configurar un WordPress público con el zip y hacer **un** pago real mínimo; grabar 1 min con las capturas de `screenshots/`. Shopify: ver abajo los pasos humanos (tienda de desarrollo + app + 1 pago real).

## Bounty Shopify
Guía completa (arquitectura, seguridad, instalación, operación): **`code/bounty-shopify/README.md`**.

- **Camino elegido**: método de pago **manual** "CoDi (pago con QR desde tu banco)" + app del **Dev Dashboard** (scopes `read_orders,write_orders`, webhooks `orders/create` y `orders/cancelled`) + **extensión de UI** en `purchase.thank-you.block.render` y `customer-account.order-status.block.render` con el componente nativo `<s-qr-code>`. Las apps de pago oficiales (Payments Apps API) requieren aprobación de Shopify; las "custom apps" del admin ya no se pueden crear (verificado en shopify.dev, dic 2026): por eso Dev Dashboard + *client credentials grant* (token de 24 h, misma organización).
- **Flujo**: `orders/create` (HMAC base64 del cuerpo crudo con el client secret) → registro idempotente + orden CoDi con `OrdersService` (ref `SH-<pedido>-<centavos>`, monto exacto, solo MXN) → la extensión pide el QR con session token + número de confirmación → Pey confirma (webhook + `GET /transaction` + `payableId`) → `orderMarkAsPaid` (Admin GraphQL 2026-10) tras releer el pedido (saldo == monto, no cancelado). Fallas → `SHOPSYNC#` + alarma + `POST /shopify/reconcile`.
- **Activación**: `cdk deploy -c shopify=true -c shopify_shop=<tienda>.myshopify.com` (sin `shopify=true` el stack queda idéntico al de antes).
- **Pruebas**: `tests/test_shopify.py` (58, memoria + moto) y 4 de síntesis en `tests/test_infra.py`. `dev/send_test_webhook.py` prueba el despliegue sin tienda.
- **Estado (9 dic)**: hecho todo lo de abajo salvo el pago real mínimo. Tienda `tanda-clara-codi.myshopify.com`, app id 458243112961, versión `codi-pey-tanda-clara-2`, bloque en Gracias y Estado del pedido con `ShopifyPaymentUrl`.
- **Lista original (humano)**: crear tienda de desarrollo (MXN) y app en el Dev Dashboard, `shopify app config link` + `shopify app deploy`, habilitar *Network access* y *Protected customer data* (nivel 1), instalar la app, cargar `SHOPIFY_CLIENT_ID/SECRET` en `ShopifySecrets`, colocar el bloque en el editor de checkout y hacer **un** pago real mínimo.
