# Demo pública · Bounty WordPress (Pey CoDi Gateway para WooCommerce)

La tienda pública corre en **WordPress Playground** (WordPress completo dentro del navegador del jurado, gratis, sin servidor que mantener). Un *blueprint* instala WooCommerce y nuestro plugin desde GitHub, pone la tienda en MXN, crea tres productos de $1 MXN o menos y conecta la pasarela con **nuestro backend en AWS** (CDK: API Gateway + Lambda en Python + DynamoDB), que crea el QR real en Pey y confirma el pago por webhook.

Cada visitante obtiene **su propia copia** de la tienda (se arma en ~20 s y entra como administrador). Nada se comparte entre visitantes salvo el backend.

## Para el líder: publicar el enlace (una sola vez, ~5 min)

```bash
# 0) La rama con el plugin v0.3.0 debe estar en main del repo público (el blueprint lo baja de GitHub).
git push origin main

# 1) Generar el enlace. Lee APP_SECRET de code/backend/.env (o del entorno); no lo imprime.
#    Tienda dedicada a la demo: demo-playground (su token queda dentro del enlace: es público por diseño).
python3 code/bounty-woocommerce/playground/build_blueprint.py > /tmp/tienda-demo-url.txt
#    -> también escribe code/bounty-woocommerce/playground/blueprint.local.json (ignorado por git)

# 2) Abrir el enlace en Chrome y hacer UNA compra real del "Café de olla" ($0.10) para confirmar.
open "$(cat /tmp/tienda-demo-url.txt)"
```

- **Enlace corto (desplegado):** https://d2zs3p9aqz129r.cloudfront.net/tienda.html redirige al enlace largo. `cdk deploy` lo publica solo si existe `playground/tienda-demo-url.local.txt` (ignorado por git): `python3 code/bounty-woocommerce/playground/build_blueprint.py > code/bounty-woocommerce/playground/tienda-demo-url.local.txt`.
- El enlace mide ~12 000 caracteres (el blueprint va en el `#`). Para uno corto: sube `blueprint.local.json` a un *gist secreto* y comparte `https://playground.wordpress.net/?blueprint-url=<URL raw del gist>` (parámetro documentado de Playground; no lo probamos con gist).
- Probar sin hacer push: `--inline` incrusta el plugin local en el enlace (~100 000 caracteres). Prueba de humo sin cobrar: `--fake-token --inline` (el backend responde 401 y el checkout muestra "No pudimos generar el cobro…").
- El tope por cobro del backend es **$1 MXN** (`max_amount=1`): por eso los productos valen $1.00, $0.50 y $0.10 y el mu-plugin de la demo deja **un solo producto por carrito**.

## Para el jurado: qué hacer (2 min)

1. Abre el enlace en una computadora (Chrome, Edge o Firefox). Espera ~20 s a que se arme la tienda.
2. En la portada "Demo CoDi" elige **Comprar Café de olla (virtual) · $0.10 MXN** (o cualquiera de los tres). Te lleva directo al pago con tus datos de ejemplo ya llenos.
3. Deja **Pagar con CoDi** y pulsa **Realizar el pedido**.
4. Verás el **QR grande**, el total, "Vence en 59:59" y los pasos. Con tu celular: **app de tu banco › CoDi › Escanear** y paga (cobro real de $0.10, llega al equipo).
5. Sin recargar, la página cambia sola a **"¡Pago recibido!"** y abre "Pedido recibido".
6. Opcional: barra de Playground › `/wp-admin/` › WooCommerce › Pedidos: el pedido pasa a **Procesando** (pagado) con la nota "Pago CoDi confirmado por el backend por el total exacto (clave de rastreo: …)".

Qué debe ver el jurado: (a) "Pagar con CoDi" en el checkout de bloques de WooCommerce; (b) el QR CoDi real de Pey en la página de pago; (c) el cambio automático a pagado tras el webhook firmado; (d) la nota con clave de rastreo en el pedido; (e) en el celular, "¿Pagas desde este cel?" para guardar el QR o copiar el código.

## Verificado y pendiente

| | Estado |
|---|---|
| Blueprint arma la tienda (WP 7.1.5 + WooCommerce 11.3.1 + plugin desde GitHub con `git:directory`, es_MX, MXN, productos, página, datos de cobro) | ✅ probado en Chrome (7 dic) |
| PHP dentro de Playground llega al API de AWS con `X-Store-Id`/`X-Store-Token` (CORS del API permite esos encabezados) | ✅ `GET /health` 200; `POST /orders` y `GET /orders/{id}` con token falso → 401 |
| Plugin v0.3.0 en WordPress 7.1.5 + WooCommerce 11.3.1 (Docker local + backend simulado) | ✅ E2E 18/18; `tests/run.php` 54/54 |
| QR en móvil (iPhone 13, 390 px): QR de 320 px, cuenta regresiva, "¿Pagas desde este cel?" abierto | ✅ `screenshots/09-movil-qr.png` |
| Cobro **real** desde Playground con el token de `demo-playground` | ⏳ lo hace el líder en el paso 2 (no se llamó a Pey en esta tarea) |
| Safari | ⚠️ no probado; recomendar Chrome/Edge/Firefox |

## Seguridad de la demo (el token va dentro del enlace)

En Playground todo corre en el navegador del visitante, así que el token de `demo-playground` es **público**. Qué permite: crear cobros de **esa** tienda (máx. $1 MXN; el dinero siempre llega a nuestra cuenta Pey, nunca a un tercero) y leer sus órdenes (montos, referencias y claves de rastreo; sin datos personales). No da acceso a tandas, a otras tiendas ni a la API key de Pey. Riesgo real: abuso (crear muchos QR y gastar cuota de Pey). Mitigaciones **ya desplegadas** (7 dic): tope de $1 MXN por orden en tiendas `demo-*`, 30 órdenes/10 min por tienda y 10 por IP, y listado de órdenes deshabilitado (403). Después del hackatón: cambiar el `APP_SECRET` o usar otra tienda invalida el enlace.

## Plan B (si Playground falla el día de la evaluación)

1. Video (abajo) + capturas de `screenshots/`.
2. Docker local (`docs/09-bounties.md`, "Contra el backend desplegado"). Una EC2 con CDK quedó evaluada pero no construida (ver `docs/DECISIONS.md`).

## Guion del video (60–90 s)

| Tiempo | Pantalla | Voz |
|---|---|---|
| 0–8 s | Portada "Demo CoDi" en Playground | "Esto es WooCommerce real con nuestro plugin Pey CoDi Gateway. Cualquiera lo abre con un enlace." |
| 8–20 s | Clic en Café de olla › checkout de bloques › "Pagar con CoDi" | "El cliente elige Pagar con CoDi. Sin tarjeta, sin terminal." |
| 20–35 s | Página de pago: QR grande, total, "Vence en 59:59" | "El plugin pide el cobro a nuestro backend en AWS —API Gateway, Lambda en Python y DynamoDB, todo con CDK— que crea el QR en Pey. La llave de Pey nunca toca WordPress." |
| 35–55 s | Toma del celular: app del banco › CoDi › Escanear › pagar $0.10 | "Escaneo con la app de mi banco y pago diez centavos, real." |
| 55–68 s | La página cambia sola a "¡Pago recibido!" › Pedido recibido | "Pey avisa por webhook firmado, el backend confirma la transacción y la página cambia sola." |
| 68–80 s | wp-admin › Pedidos › nota con clave de rastreo | "El pedido queda pagado solo si el monto es exacto, con su clave de rastreo SPEI." |
| 80–90 s | Celular con "¿Pagas desde este cel?" | "¿Compras desde el celular? Guardas el QR o copias el código. CoDi para cualquier tienda WooCommerce de México." |
