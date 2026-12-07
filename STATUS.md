# STATUS — Tanda Clara · 7 dic 2026

## ✅ Hecho y verificado (cómo)
| Qué | Verificación |
|---|---|
| Cliente Pey contrastado con `docs.pey.mx/openapi.json` (v2026-10-20): rutas, campos, validaciones, errores, paginación `nextToken`, `qrImage` PNG base64/null, payloads de webhook | Lectura del OpenAPI + páginas de webhooks; 56 tests de cliente con transporte falso (agente A) |
| Backend endurecido: validación, tokens `v1` con expiración/rotación, rate limit (429), logs JSON sin PII, errores de Pey → HTTP claros, `PeyUnknownOutcome` sin reintento ciego, GSI1 sin Scan, escrituras condicionales | pytest memoria + DynamoDB (moto) (agente B) |
| Tanda de **12 integrantes** de punta a punta (12 rondas, 132 pagos por webhook, confirmaciones, ledger sin PII) | `tests/test_b_e2e.py` |
| Revisión de seguridad independiente: 6 fallas corregidas (secretos fail-open, ruteo de webhook, metadata cruzada, etc.) | `tests/test_g_adversarial.py` (94 casos), `docs/15-revision-seguridad.md` |
| **Suite completa: 447 passed, 1 skipped** | `make test` tras el último merge |
| Pendientes de seguridad cerrados (7 dic): G-7 vigencia del token = toda la tanda + "Reenviar acceso" del organizador · G-8 WAF por IP · G-13 CSP como cabecera en CloudFront · CI en Node 24 | pytest + `cdk synth` + Playwright (paso nuevo de recuperación) |
| Front móvil-primero (vanilla JS, CSP, sin `innerHTML`, QR propio, auto-refresh, a11y) | Playwright móvil+escritorio contra el backend real en memoria (`code/web/dev/e2e_test.py`), 36 capturas en `docs/screenshots/` |
| CDK: GSI1, IAM mínimo (sin Scan ni comodines), 9 alarmas, logs 14 d, web S3+CloudFront OAC opcional | `cdk synth` sin credenciales (default y `web=true`) + 12 tests de síntesis |
| Makefile, `scripts/deploy.sh`, CI (pytest, synth, php -l, tests PHP, shellcheck; actions fijadas por SHA) | `bash -n`/shellcheck locales; **CI verde en GitHub** (pytest, synth, PHP) |
| Plugin WooCommerce v0.2.0 (nonces, escapes, HPOS, bloques, idempotencia, monto exacto MXN) | WordPress 7.1 + WooCommerce 11.3 en Docker: e2e 18/18; `php tests/run.php` 48/48; `php -l` limpio |
| orders_core: expiración, `paid_late`, anomalías, reporte por tienda paginado, idempotencia por referencia | pytest |
| Textos de entrega (descripción 472/500, instrucciones 743/1000), guion 2:40, `.srt`, lista de tomas, motion re-renderizado 1080p 48.5 s | `submission/count_words.py`, ffprobe, fotogramas revisados |
| Cifra ENIF verificada: 20 % de adultos participa en tandas (ENIF 2024, CNBV, p. 30) | PDF oficial CNBV |

## 🟡 Hecho pero sin verificar contra el mundo real
- **Ya verificado contra Pey real (7 dic):** API key, QR de $0.01 pagado desde app bancaria, webhook `codi.qr.payment_received` firmado recibido y verificado en AWS, `GET /transaction` = PAID. Falta: push CoDi, registro de CLABE por API, una tanda completa con celulares reales.
- Hallazgo real: `GET /transaction` **no** trae nuestra `externalMetadata`; sí trae `payableType: API_CODI_QR` + `payableId` = id del QR. Ahora cada pago se amarra a su QR por `payableId` (tandas y órdenes). Su `metadata` incluye la CLABE de quien paga: nunca se guarda ni se loguea.
- **Despliegue en AWS** (`make deploy`, Secrets Manager, alarmas, CloudFront). Solo `synth`.
- Plugin instalado desde la UI de WordPress con el zip; PHP 7.4; correos.

## 🔴 Bloqueado (necesita a Saul)
- API key de Pey, CLABEs activas (hasta 5 días hábiles), credenciales AWS, respuesta del organizador.

## Pendientes conocidos (no bloquean la demo)
Ninguno de seguridad abierto (ver `docs/15`). Aceptados para el demo: G-9 a G-12. El WAF cuesta ~US$6/mes: si la cuenta es personal y quieres $0, despliega con `-c waf=false`.

---

## 🚀 Desplegado (7 dic 2026)
- AWS `us-east-1`, plan gratuito (US$100 de crédito, sin cobros a la tarjeta). Login con `aws login` (sin llaves permanentes).
- App: https://d2zs3p9aqz129r.cloudfront.net · API `/health` OK · tope por cobro: **$1 MXN** (`max_amount=1`).
- Secretos: `PEY_API_KEY` y `APP_SECRET` cargados; **falta `PEY_WEBHOOK_SECRET`** (crear webhook en Pey → pegar `whsec_` en `code/backend/.env` → `make secrets`).
- URLs exactas (API, webhook): `code/backend/infra/cdk.out/outputs.json` (no se sube a git).

## 🧑‍💻 NECESITA HUMANO (Saul, en este orden)

### 🔗 Links (dónde iniciar sesión / crear cuentas)
| Para qué | Link |
|---|---|
| Pey: crear perfil | https://portal.pey.mx |
| Pey: cuenta de pago CoDi (Finanzas) | https://portal.pey.mx/finance |
| Pey: API key y webhook (Desarrollador) | https://portal.pey.mx/developers |
| Pey: tutorial API key (incluye la CLABE de prueba que se activa al instante) | https://docs.pey.mx/docs/tutorials/getting-started/create-an-api-key/ |
| Pey: tutorial webhooks (1 webhook por API key) | https://docs.pey.mx/docs/tutorials/getting-started/set-up-webhooks/ |
| Hackatón: registro y premios | https://pey.build · https://pey.build/prizes |
| AWS: crear cuenta | https://signin.aws.amazon.com/signup?request_type=register |
| AWS: llaves de acceso para `aws configure` (IAM) | https://console.aws.amazon.com/iam/home#/security_credentials |
| AWS: alerta de presupuesto | https://console.aws.amazon.com/billing/home#/budgets |
| AWS CLI (instalar) | https://aws.amazon.com/cli/ |
| GitHub: ocultar tu correo | https://github.com/settings/emails |
| Repo y CI | https://github.com/saulwade/pey-hackathon-tandas · https://github.com/saulwade/pey-hackathon-tandas/actions |

### 1. API key de Pey + registrar mínimo 3 CLABEs — **HOY/lunes a primera hora**
Carga la llave sin que quede en el historial ni en archivos:
```bash
cd code/backend && read -rs PEY_API_KEY && export PEY_API_KEY
```
Una vez por integrante (nombre legal y CLABE reales; tarda hasta 5 días hábiles):
```bash
python3 scripts/register_bank_account.py --alias Saul --name "NOMBRE LEGAL COMPLETO" --clabe 000000000000000000
```
Guarda el `id` que devuelve y consulta el estado:
```bash
python3 scripts/register_bank_account.py --status BANK_ACCOUNT_ID
```
Si no llegan a `ACTIVE` el jueves → demo en modo `collector` (dilo con honestidad en el video).

### 2. AWS + deploy + secretos + webhook
```bash
aws configure
```
```bash
make venv && make test
```
```bash
make deploy-guided
```
El script despliega, pide `PEY_API_KEY`, `PEY_WEBHOOK_SECRET` y `APP_SECRET` (o lo genera aleatorio) con entrada oculta. Luego en el panel de Pey crea el webhook apuntando a la `WebhookUrl` impresa, copia el `whsec_...` y vuelve a cargar el secreto (paso 7 del script). Mientras pruebas: `make deploy MAX_AMOUNT=1`. Confirma el correo de alarmas de SNS si pusiste `ALARM_EMAIL`. Runbook: `docs/06-arquitectura.md`.

### 3. Smoke real con $0.01 (no se devuelve)
```bash
cd code/backend && read -rs PEY_API_KEY && export PEY_API_KEY
```
```bash
python3 scripts/smoke_pey.py --yes --poll 120
```
Paga el QR desde tu app bancaria; confirma que llega el webhook (`aws logs tail <WebhookFnLogGroup> --since 15m`, ver docs/06) y anota qué trae `GET /transaction` (¿`metadata.externalMetadata`? ¿`datePaid` en segundos?). Repite con `--bank-account-id ID` cuando haya CLABE `ACTIVE`.

### 4. Preguntas al organizador
Texto listo para copiar: [`submission/preguntas-organizador.md`](submission/preguntas-organizador.md).

### 5. Grabación (jueves 10 en la noche) y voz en off (viernes)
Tomas: [`video/lista-de-tomas.md`](video/lista-de-tomas.md) · guion: [`video/guion-voz.md`](video/guion-voz.md) · subtítulos: [`video/subtitulos.srt`](video/subtitulos.srt). Llena `[URL DEL DEMO]` e `[INTEGRANTES]` en `video/motion/scenes.html` y re-renderiza. Luego llena todos los `[CONFIRMAR…]` de `submission/` y corre `python3 submission/count_words.py`.

### 6. Privacidad del repo (decisión tuya)
Hecho para lo nuevo: este repo ya tiene `git config --local user.email` = tu correo `noreply` de GitHub, así que los commits desde el 7 dic ya no muestran tu correo. Los commits anteriores sí lo muestran; borrarlo de ahí exige reescribir el historial y `push --force` (no lo hice). Activa también "Keep my email addresses private" en https://github.com/settings/emails.
