<!-- NOTA PARA SAUL (no se pega en el formulario; count_words.py no cuenta comentarios HTML):
Sin [CONFIRMAR] pendientes (11 dic): tanda real de 2 integrantes grabada en el video.
Límite: 500 palabras. Corre `python3 submission/count_words.py` antes de pegar. -->

# Tanda Clara

**Tandas con CoDi. Sin custodia. Con evidencia.**

## El problema

La tanda es una de las formas de ahorro más comunes en México: según la ENIF 2024, el 20% de la población adulta participa en tandas (CNBV, *ENIF 2024: Reporte de resultados*, p. 30). Su punto débil: una persona junta el dinero y hay que confiar en ella. Si se atrasa, desaparece o alguien dice "yo sí pagué", no hay evidencia.

## Qué hace

Tanda Clara elimina a la persona que guarda el dinero. Cada cuota se cobra por CoDi con el `bankAccountId` de quien recibe esa ronda: el dinero liquida directo en su CLABE. La app nunca recibe, concentra ni custodia fondos; solo orquesta cobros y registra evidencia.

Flujo: alguien crea la tanda y comparte la liga por WhatsApp → cada integrante se une con su nombre, celular y CLABE, con consentimiento explícito → en cada ronda, quien paga toca **"Pagar desde este cel"** (le llega un cobro CoDi a su app bancaria, sin escanear nada) o escanea el QR desde otro teléfono → la fila se pone verde sola con la clave de rastreo → quien recibe toca **"Recibí"** y se abre la siguiente ronda. Recordatorios por push CoDi y "¿quién falta?" por WhatsApp.

## Cómo usa la API de Pey

- **Cuentas Destino**: cada integrante registra su CLABE bajo la API key del proyecto; dispersión directa, sin concentrar pagos de terceros.
- **QR CoDi y push CoDi con `bankAccountId`** de quien recibe la ronda, por el monto exacto.
- **Webhooks Standard Webhooks** verificados sobre el cuerpo crudo (firma y ventana de tiempo).
- **`GET /transaction/{id}`** antes de acreditar: estado PAID, monto exacto y `payableId` igual al QR de esa cuota.
- **Idempotencia**: un webhook repetido no acredita dos veces; como Pey no ofrece idempotency key, nunca reintentamos un POST a ciegas.
- **Conciliación** programada que recupera pagos cuyo webhook se perdió.
- **Libro público** por tanda: nombres abreviados y clave de rastreo, **sin teléfonos ni CLABEs**.

Verificado contra Pey real: QR CoDi de $0.01 pagado desde una app bancaria, webhook firmado verificado en AWS y `GET /transaction` = PAID, amarrado a su QR por `payableId`. Y una tanda real (11 dic): QR de $1 pagado desde la app del banco; la fila se puso verde sola 23 s después de generarse el QR.

## Ejecución

Desplegado en AWS con CDK: Lambda en Python, API Gateway, DynamoDB, CloudFront y WAF; secretos en Secrets Manager. 638 pruebas automatizadas en verde (memoria, DynamoDB simulado, síntesis CDK y casos adversarios) y una revisión de seguridad independiente. Demo: https://d2zs3p9aqz129r.cloudfront.net

## Bounties

**Este proyecto también participa en los bounties de WordPress/WooCommerce y de Shopify.** El mismo backend de órdenes cobra con CoDi en tiendas: un plugin de WooCommerce y una app de Shopify que muestra el QR en la página de gracias y marca el pedido como pagado.

## Por qué importa

La tanda ya funciona; lo que falla es la confianza. Tanda Clara no pide abrir cuentas ni instalar apps: usa CoDi, que ya está en la app de tu banco. No presta ni cobra intereses.
