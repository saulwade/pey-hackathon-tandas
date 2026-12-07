=== Pey CoDi Gateway ===
Contributors: tandaclara
Tags: woocommerce, codi, pagos, mexico, qr
Requires at least: 6.3
Tested up to: 6.9
Requires PHP: 7.4
WC requires at least: 8.0
WC tested up to: 10.3
Stable tag: 0.2.0
License: GPLv2 or later
License URI: https://www.gnu.org/licenses/gpl-2.0.html

Cobra en tu tienda WooCommerce con un código QR CoDi. El dinero llega por SPEI/CoDi; el pedido se confirma solo cuando tu backend verifica el pago con Pey.

== Description ==

El cliente elige "Pagar con CoDi", ve un código QR, lo escanea con la app de su banco y paga. La página consulta el estado cada pocos segundos y, cuando tu backend confirma el pago **por el total exacto en MXN**, el pedido pasa a "Procesando" (o "Completado" si es virtual/descargable).

Arquitectura:

* Este plugin **no** guarda la API key de Pey. Habla con tu propio backend (AWS CDK: API Gateway + Lambda en Python + DynamoDB) usando un ID y un token de tienda.
* El backend crea el QR en Pey, recibe el webhook firmado, confirma con `GET /transaction/{id}` y responde el estado.
* Reintentar el pago del mismo pedido no genera dos QRs (idempotencia por referencia). Si el QR vence, el cliente puede generar uno nuevo.

Seguridad:

* El sondeo exige nonce de WordPress + clave del pedido (order key) y, si el pedido es de un cliente registrado, que sea ese cliente.
* El token de tienda nunca se imprime en el HTML (campo de solo escritura) y puede definirse como constante `PEY_CODI_STORE_TOKEN` en `wp-config.php`.
* Solo se marca pagado si el backend responde `paid`/`paid_late` para la misma orden, con `amountCents` igual al total y `currency` MXN. Se marca una sola vez aunque haya sondeos simultáneos.
* Llamadas HTTP con `wp_remote_request`, timeout de 15 s, sin redirecciones y verificando TLS. URL del backend obligatoriamente https (http solo en "modo desarrollo" hacia localhost/host.docker.internal).
* Compatible con HPOS (tablas de pedidos de alto rendimiento) y con el checkout de bloques.

== Installation ==

1. Despliega el backend (repositorio, `code/backend/infra`, `cdk deploy`) y anota la salida `ApiUrl`.
2. Genera el token de tu tienda: `APP_SECRET=<el mismo de Secrets Manager> python3 code/backend/scripts/make_store_token.py mi-tienda`.
3. En WordPress: Plugins → Añadir nuevo → Subir plugin → `pey-codi-gateway.zip` → Activar.
4. WooCommerce → Ajustes → Pagos → CoDi (Pey): activa, pega URL del backend, ID de tienda y token. La moneda de la tienda debe ser MXN.

== Frequently Asked Questions ==

= ¿Hay modo de pruebas? =
Pey no tiene sandbox. Para desarrollo local usa el backend simulado del repositorio (`code/bounty-woocommerce/dev/backend_sim.py`). En real, prueba con montos mínimos.

= ¿Qué pasa si el cliente paga después de que venció el QR? =
El backend lo registra como `paid_late` solo si Pey confirma un pago real. Si el pedido seguía pendiente se completa con una nota; si ya estaba cancelado pasa a "En espera" para que revises inventario.

= ¿Reembolsos? =
No están soportados.

== Changelog ==

= 0.2.0 =
* Endurecimiento: nonces, permisos del sondeo, escapes, validación de ajustes, token oculto, timeouts.
* Validación estricta de monto (centavos) y moneda; idempotencia al completar pedidos.
* HPOS y checkout de bloques. Textos traducibles (es_MX). uninstall.php.

= 0.1.0 =
* Versión inicial del hackatón.
