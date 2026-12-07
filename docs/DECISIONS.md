# Registro de decisiones

| Fecha | Decisión | Motivo |
|---|---|---|
| 2026-12-06 | Repo git en la raíz del kit; cada agente trabaja en su worktree y el líder integra uno por uno (pytest + cdk synth tras cada merge). | Paralelismo sin pisarse. |
| 2026-12-06 | Rutas `/orders` movidas de `handlers/api.py` a `handlers/orders_api.py` (sin cambio de comportamiento). | Dar dueño exclusivo al agente E sin chocar con B en `api.py`. |
| 2026-12-06 | Contratos compartidos en `docs/CONTRACTS.md`; firmas públicas congeladas salvo aviso al líder. | Evitar roturas cruzadas entre agentes. |
| 2026-12-06 | GSI `GSI1` (`gsi1pk`/`gsi1sk`) definido por el líder; B lo usa en repo/tests, D lo declara en CDK. | Reemplazar el Scan de `list_active_tandas` sin que dos agentes editen la misma pieza. |
| 2026-12-06 | Docker Desktop estaba apagado y `php` no está instalado al arrancar; E intenta levantarlos y, si no, deja pruebas unitarias PHP / `php -l` en CI. | Limitación del entorno. |
| 2026-12-06 | Cifra de impacto: 20 % de la población adulta participa en tandas (ENIF 2024, CNBV p. 30). Se corrige "de quienes ahorran informalmente". | Verificado en fuente oficial por agente F. |
| 2026-12-06 | Token de miembro pasa a `v1.<exp>.<gen>.<hmac>` (90 días, rotable); el formato viejo deja de aceptarse. | Expiración y revocación sin sesiones; el front trata el token como opaco. |
| 2026-12-06 | Errores de negocio de estado → 409, rechazos de Pey → 422, Pey caído → 503, no-organizador/no-receptor → 403. | Semántica HTTP clara para el front y el plugin. |
| 2026-12-06 | `legacy_scan` por defecto `false`: ninguna Lambda tiene `dynamodb:Scan`. | B migró `list_tandas` a Query sobre GSI1. |
| 2026-12-07 | Vigencia del token = toda la tanda + 30 días (90–420) y "Reenviar acceso" del organizador por lugar (G-7). Se descartó OTP por SMS. | SMS requiere proveedor y costo; quien organiza ya conoce a todos y comparte por WhatsApp. |
| 2026-12-07 | WAF regional con límite por IP 1000/5 min, activado por defecto, sin aplicar al webhook (G-8). | El throttle del stage es global; ~US$6/mes es aceptable para la demo; generoso por CGNAT. |
| 2026-12-07 | CSP como cabecera en CloudFront con el dominio exacto del API (G-13); `<meta>` solo para local. | La cabecera es la fuente fuerte y conoce el dominio real al desplegar. |
| 2026-12-07 | Actions de CI actualizadas a versiones Node 24 (por SHA) y Node 22 para `cdk`. | Avisos de deprecación de Node 20. |
| 2026-12-07 | Commits nuevos con correo `noreply` de GitHub (config local). Sin reescribir historial. | Privacidad sin `push --force` en un repo ya público. |
| 2026-12-07 | Bounty Shopify por método de pago manual + app del Dev Dashboard + extensión en gracias/estado del pedido, no Payments Apps API. | Las apps de pago requieren aprobación de Shopify; las custom apps del admin ya no se pueden crear (shopify.dev, dic 2026). |
| 2026-12-07 | Token de Admin API por *client credentials* (24 h, en memoria); `SHOPIFY_ADMIN_TOKEN` fijo solo como alternativa legacy. Secreto `ShopifySecrets` separado del de Pey. | No hay token permanente que guardar en apps del Dev Dashboard; separar facilita ceder/rotar. |
| 2026-12-07 | El QR del pedido se autoriza con session token de Shopify **más** el número de confirmación (hash SHA-256 guardado). | Los ids de pedido son secuenciales y el session token lo obtiene cualquier visitante del checkout. |
| 2026-12-07 | Se marca pagado en Shopify solo si el saldo pendiente == monto cobrado y el pedido no está cancelado; si no, `needs_review` (nunca se ignora dinero real). Fallas de Shopify no hacen fallar el webhook de Pey: conciliación por `SHOPSYNC#` + alarma. | Evitar marcar montos distintos y reintentos de Pey innecesarios. |
| 2026-12-07 | El QR se muestra con `<s-qr-code content=qrString>` nativo de Shopify; la página hospedada (`/shopify/pay`) es respaldo. Se crea el QR en el webhook (best effort) y, si falla, al abrir la página. | `data:` en `<s-image>` no está documentado para checkout; Shopify corta webhooks a 5 s. |
