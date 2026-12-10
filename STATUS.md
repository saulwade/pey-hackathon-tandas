# STATUS — Tanda Clara · 7 dic 2026

## ✅ Hecho y verificado (cómo)
| Qué | Verificación |
|---|---|
| Cliente Pey contrastado con `docs.pey.mx/openapi.json` (v2026-10-20): rutas, campos, validaciones, errores, paginación `nextToken`, `qrImage` PNG base64/null, payloads de webhook | Lectura del OpenAPI + páginas de webhooks; 56 tests de cliente con transporte falso (agente A) |
| Backend endurecido: validación, tokens `v1` con expiración/rotación, rate limit (429), logs JSON sin PII, errores de Pey → HTTP claros, `PeyUnknownOutcome` sin reintento ciego, GSI1 sin Scan, escrituras condicionales | pytest memoria + DynamoDB (moto) (agente B) |
| Tanda de **12 integrantes** de punta a punta (12 rondas, 132 pagos por webhook, confirmaciones, ledger sin PII) | `tests/test_b_e2e.py` |
| Revisión de seguridad independiente: 6 fallas corregidas (secretos fail-open, ruteo de webhook, metadata cruzada, etc.) | `tests/test_g_adversarial.py` (94 casos), `docs/15-revision-seguridad.md` |
| **Suite completa: 620 passed, 1 skipped** | `make test` tras la ronda adversaria del 9 dic (22 bugs corregidos con su prueba) |
| **Cumplimiento §7:** sin modo `collector` (API → 400 `mode_not_allowed`, front sin la opción); el dinero nunca pasa por una cuenta del proyecto. Correo a legal@pey.mx enviado y **respondido el 7 dic: esquema válido, sin ajustes** (texto y resumen en `submission/correo-legal-pey.md`) | pytest + revisión de textos (cero menciones de collector en `submission/` y `video/`) |
| "Pagar desde este cel" (push CoDi, cooldown 600 s, 3/10 min), "¿Quién falta?" y recordatorio por WhatsApp (solo nombres abreviados) | pytest (`test_core_push.py`) + Playwright móvil/escritorio |
| Bounty WordPress: plugin v0.3.0 + **tienda pública en WordPress Playground** (blueprint, $0, sin servidor), referencia con clave por sitio | `php tests/run.php` 54/54, e2e Docker 18/18, blueprint probado en Chrome contra el API real (401 con token falso) |
| `/orders` endurecido para tiendas `demo-*` (tope $1, 30/10 min por tienda, 10 por IP, sin listado) | pytest |
| Bounty Shopify: `shopify_core`, Lambda `ShopifyFn` opcional (`-c shopify=true`), extensión con `<s-qr-code>` | pytest (58 nuevas) + `cdk synth` 3 variantes |
| Deck de 8 láminas (`submission/deck/`: pptx + html), textos de entrega sin collector, guion de 2:56 | `count_words.py`: descripción 481/500, instrucciones 918/1000 |
| Pendientes de seguridad cerrados (7 dic): G-7 vigencia del token = toda la tanda + "Reenviar acceso" del organizador · G-8 WAF por IP · G-13 CSP como cabecera en CloudFront · CI en Node 24 | pytest + `cdk synth` + Playwright (paso nuevo de recuperación) |
| Front móvil-primero (vanilla JS, CSP, sin `innerHTML`, QR propio, auto-refresh, a11y) | Playwright móvil+escritorio contra el backend real en memoria (`code/web/dev/e2e_test.py`), 36 capturas en `docs/screenshots/` |
| CDK: GSI1, IAM mínimo (sin Scan ni comodines), 9 alarmas, logs 14 d, web S3+CloudFront OAC opcional | `cdk synth` sin credenciales (default y `web=true`) + 12 tests de síntesis |
| Makefile, `scripts/deploy.sh`, CI (pytest, synth, php -l, tests PHP, shellcheck; actions fijadas por SHA) | `bash -n`/shellcheck locales; **CI verde en GitHub** (pytest, synth, PHP) |
| Plugin WooCommerce v0.2.0 (nonces, escapes, HPOS, bloques, idempotencia, monto exacto MXN) | WordPress 7.1 + WooCommerce 11.3 en Docker: e2e 18/18; `php tests/run.php` 48/48; `php -l` limpio |
| orders_core: expiración, `paid_late`, anomalías, reporte por tienda paginado, idempotencia por referencia | pytest |
| Textos de entrega (descripción 472/500, instrucciones 743/1000), guion 2:40, `.srt`, lista de tomas, motion re-renderizado 1080p 48.5 s | `submission/count_words.py`, ffprobe, fotogramas revisados |
| Cifra ENIF verificada: 20 % de adultos participa en tandas (ENIF 2024, CNBV, p. 30) | PDF oficial CNBV |

## 🟡 Hecho pero sin verificar contra el mundo real
- **Verificado contra Pey real (7 dic):** API key, QR de $0.01 pagado desde app bancaria, webhook firmado recibido y verificado en AWS, `GET /transaction` = PAID. Cada pago se amarra a su QR por `payableId` (Pey no devuelve nuestra `externalMetadata`).
- **Push CoDi ("Pagar desde este cel") no probado con Pey real.** No sabemos qué `payableType` trae una transacción de push ni si llega a todos los bancos. El QR sigue visible como alternativa.
- **Tienda WordPress Playground** (https://d2zs3p9aqz129r.cloudfront.net/tienda.html): ✅ **verificado de punta a punta el 7 dic**: pedido #15 de $0.10 pagado desde la app bancaria de Saul, webhook `order_paid` en AWS y la tienda pasó sola a "Pedido recibido". Safari sin probar.
- **Shopify (9 dic):** tienda `tanda-clara-codi.myshopify.com` (MXN), método manual CoDi, app "CoDi con Pey" desplegada (versión `codi-pey-tanda-clara-2`) e instalada, secretos en `ShopifySecrets`, bloque "Pago CoDi (QR)" en Gracias y Estado del pedido, producto "Café de olla (virtual)" de $0.10. Endpoints responden (webhook sin firma → 401). ✅ **Pedido #1001 de $0.10 pagado con CoDi real y marcado PAID en Shopify (9 dic, 22:44).** El bloque del checkout no mostraba el QR porque Shopify reusa un session token vencido: corregido y desplegado el 9 dic (se aceptan tokens emitidos < 24 h; también `OrderIdentity`). Verificado contra AWS con token reusado; falta verlo en una compra nueva.
- Tanda completa con 3 celulares reales: pendiente (jueves).

## 🚀 Desplegado
- AWS `us-east-1`, plan gratuito (US$100 de crédito, sin cobros a la tarjeta). Login con `aws login`.
- App: https://d2zs3p9aqz129r.cloudfront.net · tope por cobro: **$1 MXN** (`max_amount=1`). Secretos: `PEY_API_KEY`, `PEY_WEBHOOK_SECRET`, `APP_SECRET` cargados.
- Redesplegado el 9 dic con Shopify (`-c shopify=true -c shopify_shop=tanda-clara-codi.myshopify.com`). **Siempre** incluir esas banderas al redesplegar o se borra Shopify.
- URLs exactas: `code/backend/infra/cdk.out/outputs.json` (no se sube a git).

## 🧑‍💻 PENDIENTES DE SAUL (en orden)
1. ✅ ~~**Leer la respuesta de legal@pey.mx** cuando llegue (al 7 dic, sin respuesta). Si confirman, cita la respuesta en la entrega; si piden ajustes, avísame.~~ (hecho 7 dic)
2. **Portal del hackatón:** el portal no tiene campo de comentarios; la mención de bounties va en "Instrucciones para probarlo" al enviar. Texto listo en `submission/portal-envio.md`.
3. ~~Integrantes~~ hecho: equipo de 1 (Saul Sharif Wade Silva) en entrega, deck y motion. Solo confirma "mayor de 18" en `submission/integrantes.md`.
4. ✅ ~~**Shopify:** pago real~~ (hecho 9 dic). QR del bloque corregido; confirmarlo en la próxima compra.
5. ✅ ~~**Tienda WordPress:** pagar desde tu app bancaria un QR de $0.10 de https://d2zs3p9aqz129r.cloudfront.net/tienda.html (Café de olla) y confirmar que cambia a "¡Pago recibido!".~~ (hecho 7 dic)
6. **Jueves 10 en la noche:** tanda real con 3 celulares (QR y "Pagar desde este cel") y grabación. Cuota de prueba de **$1** para no cambiar el tope (`max_amount=1`, lo que prometen las instrucciones). Tapar en el video CLABE, teléfono, saldo y titular de las apps bancarias (Reglas §16). Confirmar antes en portal.pey.mx que las CLABEs estén ACTIVE.
7. **Viernes:** voz en off (`video/guion-voz.md`), llenar los `[CONFIRMAR…]` de `submission/` (liga, tiempo, banco del push, URL del video) y correr `python3 submission/count_words.py`.
8. **Enviar en cuanto estén video y [CONFIRMAR]** (cierre oficial ampliado: **mar 15 dic 23:59 CDMX**; resultados 19 dic).
9. Preguntas al organizador (opcional): `submission/preguntas-organizador.md`.

## Pendientes técnicos conocidos (no bloquean)
- Seguridad: ninguno abierto (ver `docs/15`); aceptados G-9 a G-12. WAF ~US$6–11/mes (cubierto por créditos).
- El token de la tienda `demo-playground` es público por diseño (va dentro del enlace); mitigado con tope $1 y límites por IP/tienda.
- EC2 para WordPress queda como plan B en `docs/DECISIONS.md` si Playground falla con el jurado.

## 🔗 Links
| Para qué | Link |
|---|---|
| Pey: panel / Finanzas / Desarrollador | https://portal.pey.mx · https://portal.pey.mx/finance · https://portal.pey.mx/developers |
| Hackatón: portal y premios | https://pey.build/portal · https://pey.build/prizes |
| Shopify: Dev Dashboard / Partners | https://dev.shopify.com/dashboard · https://www.shopify.com/partners |
| AWS: consola y presupuesto | https://console.aws.amazon.com · https://console.aws.amazon.com/billing/home#/budgets |
| Repo y CI | https://github.com/saulwade/pey-hackathon-tandas · https://github.com/saulwade/pey-hackathon-tandas/actions |
