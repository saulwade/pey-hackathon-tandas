=== Pey CoDi Gateway ===
Contributors: tandaclara
Tags: woocommerce, codi, pagos, mexico, qr
Requires at least: 6.5
Tested up to: 7.1
Requires PHP: 7.4
Requires Plugins: woocommerce
WC requires at least: 8.0
WC tested up to: 11.3
Stable tag: 0.3.0
License: GPLv2 or later
License URI: https://www.gnu.org/licenses/gpl-2.0.html

Cobra con un código QR CoDi en tu tienda WooCommerce. El cliente paga desde la app de su banco y el pedido se confirma solo.

== Description ==

**Pey CoDi Gateway** agrega "Pagar con CoDi" a tu checkout de WooCommerce (clásico y de bloques). El cliente ve un QR grande, lo escanea con la app de su banco y paga por SPEI/CoDi: sin tarjeta, sin terminal y sin datos bancarios en tu sitio.

Cómo funciona para tu cliente:

1. Elige "Pagar con CoDi" y confirma el pedido.
2. Ve el QR con el total y una cuenta regresiva. Abre la app de su banco › CoDi › Escanear.
3. Paga. La página cambia sola a "¡Pago recibido!" y lo lleva a su pedido.
4. ¿Compra desde el celular? Puede guardar la imagen del QR o copiar el código CoDi.

Cómo funciona para tu tienda:

* El pedido pasa a "Procesando" (o "Completado" si es virtual) **solo** cuando tu backend confirma con Pey un pago por el **total exacto en MXN**.
* Cada pago deja una nota en el pedido con la clave de rastreo SPEI.
* Si el QR vence, el cliente genera uno nuevo con un clic. Si alguien paga tarde, el pedido no se pierde: se marca para revisión.

Arquitectura (sin llaves de Pey en WordPress):

* El plugin habla con **tu propio backend** en AWS (AWS CDK: API Gateway + Lambda en Python + DynamoDB) usando un ID y un token de tienda. La API key de Pey vive solo en AWS Secrets Manager.
* El backend crea el QR en Pey, recibe el webhook firmado (Standard Webhooks), confirma con `GET /transaction/{id}` y responde el estado.
* Reintentar el pago del mismo pedido no genera dos QRs (idempotencia por referencia, única por sitio).

Seguridad:

* El sondeo del estado exige nonce de WordPress + clave del pedido (order key) y, si el pedido es de un cliente registrado, que sea ese cliente.
* El token de tienda nunca se imprime en el HTML (campo de solo escritura) y puede definirse como constante `PEY_CODI_STORE_TOKEN` en `wp-config.php`.
* Solo se marca pagado si el backend responde `paid`/`paid_late` para la misma orden, con `amountCents` igual al total y `currency` MXN. Se marca una sola vez aunque lleguen sondeos simultáneos.
* Llamadas con `wp_remote_request`: timeout de 15 s, sin redirecciones y verificando TLS. URL del backend obligatoriamente https (http solo en "modo desarrollo" hacia localhost/host.docker.internal).
* Compatible con HPOS (tablas de pedidos de alto rendimiento) y con el checkout de bloques.

= Servicio externo =

Este plugin se conecta a **tu** backend (la URL que configuras) para crear cobros y consultar su estado. Ese backend usa la API de Pey (https://pey.mx) para generar los QR CoDi. Se envían: monto, referencia del pedido y la descripción "Pedido N". No se envían nombre, correo ni dirección del cliente.

== Installation ==

1. Despliega el backend (repositorio, `code/backend/infra`, `cdk deploy`) y anota la salida `ApiUrl`.
2. Genera el token de tu tienda: `APP_SECRET=<el mismo de Secrets Manager> python3 code/backend/scripts/make_store_token.py mi-tienda`.
3. En WordPress: Plugins › Añadir nuevo › Subir plugin › `pey-codi-gateway.zip` › Activar.
4. WooCommerce › Ajustes › Pagos › CoDi (Pey): activa, pega la URL del backend, el ID de tienda y el token.
5. La moneda de la tienda debe ser peso mexicano (MXN).

== Frequently Asked Questions ==

= ¿Necesito una cuenta de Pey? =
Sí. El backend usa tu API key de Pey y el dinero llega a la cuenta CoDi que registraste ahí.

= ¿Hay modo de pruebas? =
Pey no tiene sandbox. Para desarrollo local usa el backend simulado del repositorio (`code/bounty-woocommerce/dev/backend_sim.py`). En real, prueba con montos mínimos (el backend tiene un tope por cobro configurable).

= Mi cliente compra desde el celular, ¿cómo escanea? =
Debajo del QR está "¿Pagas desde este cel?": puede guardar la imagen del QR y abrirla desde la app de su banco (CoDi › Escanear › galería, si su app lo permite) o copiar el código CoDi.

= ¿Qué pasa si el cliente paga después de que venció el QR? =
El backend lo registra como `paid_late` solo si Pey confirma un pago real. Si el pedido seguía pendiente se completa con una nota; si ya estaba cancelado pasa a "En espera" para que revises inventario.

= ¿Puedo usar el mismo ID de tienda en varios sitios? =
Sí. Cada instalación genera una clave aleatoria que se agrega a la referencia, así el pedido #15 de un sitio nunca reutiliza el cobro del pedido #15 de otro.

= ¿Reembolsos? =
No están soportados desde el plugin; hazlos por transferencia desde tu banco.

== Screenshots ==

1. "Pagar con CoDi" en el checkout de bloques.
2. Página de pago: QR grande, total, cuenta regresiva y pasos.
3. "¿Pagas desde este cel?": guardar imagen o copiar el código.
4. Pedido confirmado con la clave de rastreo en las notas.
5. Ajustes de la pasarela (el token nunca se muestra).

== Changelog ==

= 0.3.0 =
* QR adaptable a móvil (hasta 320 px, nítido), pasos numerados, cuenta regresiva y estado con color.
* "¿Pagas desde este cel?": guardar imagen del QR y copiar el código CoDi.
* Referencia única por sitio (clave aleatoria): evita reutilizar cobros entre instalaciones que comparten ID de tienda.
* Probado con WordPress 7.1 y WooCommerce 11.3 (también en WordPress Playground).

= 0.2.0 =
* Endurecimiento: nonces, permisos del sondeo, escapes, validación de ajustes, token oculto, timeouts.
* Validación estricta de monto (centavos) y moneda; idempotencia al completar pedidos.
* HPOS y checkout de bloques. Textos traducibles (es_MX). uninstall.php.

= 0.1.0 =
* Versión inicial del hackatón.

== Upgrade Notice ==

= 0.3.0 =
Mejor experiencia en móvil y referencias únicas por sitio. Actualización recomendada.
