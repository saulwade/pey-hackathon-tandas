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
| 2026-12-07 | Se elimina el modo `collector` como opción de usuario: API → 400 `mode_not_allowed`, front sin la opción; soporte interno solo con `TandaService(allow_collector=True)` en tests. | Reglas oficiales del hackatón §7: prohibido concentrar pagos de terceros; sí se permite dispersión directa a terceros (cada cuota a la CLABE de quien recibe). |
| 2026-12-07 | "Pagar desde este cel": push CoDi (`POST /codi/pn`) solo al celular registrado del miembro, sin reintento ciego (cooldown 600 s = vigencia de la push) y 3/10 min por miembro; el QR sigue visible como alternativa. | Quien abre la tanda en su celular no puede escanear el QR con ese mismo celular; la push no llega a todos los bancos. |
| 2026-12-07 | Recordatorios a grupo por WhatsApp desde el front (`navigator.share` / `wa.me`), solo nombres abreviados + link. | Las tandas viven en grupos de WhatsApp; sin enviar PII ni depender de un proveedor de mensajes. |
| 2026-12-07 | Tienda pública del bounty WordPress en **WordPress Playground** (blueprint `code/bounty-woocommerce/playground/`), no en EC2. Descartada por ahora la EC2 t4g.small + CloudFront por CDK (~US$12–15/mes, cubierto por créditos, pero más piezas que mantener, parchear y exponer). | Verificado en Chrome: el blueprint arma WP 7.1.5 + WooCommerce 11.3.1 + plugin (`git:directory` del repo público) en ~20 s y el PHP de Playground llega al API de AWS (las peticiones salen con `fetch()` directo; el CORS del API ya permite `x-store-id`/`x-store-token`). Costo $0 y sin servidor. Contra: el token de la tienda `demo-playground` va dentro del enlace (público por diseño; tope $1 MXN, un producto por carrito); Safari sin probar. |
| 2026-12-07 | Plugin v0.3.0: la referencia lleva una clave aleatoria por sitio (`WC-<clave>-<pedido>-<centavos>`). | Cada copia de Playground numera pedidos desde 1: sin la clave, el pedido #15 de un jurado reutilizaría la orden (y el pago) del #15 de otro. |
