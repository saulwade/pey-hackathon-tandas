<div align="center">

# 🎮 TANDA CLARA 🎮
### *La tanda de toda la vida… ahora sin jefe final que se pele con tu lana* 💸

**Hackatón México 2026 · Pey / CoDi** — Player 1: **Saul** · Equipo: *[INTEGRANTES]*

![CoDi](https://img.shields.io/badge/CoDi-Pey%20API-e6007e?style=for-the-badge)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)
![AWS CDK](https://img.shields.io/badge/AWS-CDK%20%2B%20Lambda%20%2B%20DynamoDB-FF9900?style=for-the-badge&logo=amazonaws&logoColor=white)
![Tests](https://img.shields.io/badge/tests-620%20passed-2ea44f?style=for-the-badge&logo=pytest&logoColor=white)
![WooCommerce](https://img.shields.io/badge/WooCommerce-plugin%20CoDi-96588A?style=for-the-badge&logo=woocommerce&logoColor=white)
![Custodia](https://img.shields.io/badge/custodia-0%25-black?style=for-the-badge)

```
 ████████╗ █████╗ ███╗   ██╗██████╗  █████╗      ██████╗██╗      █████╗ ██████╗  █████╗
 ╚══██╔══╝██╔══██╗████╗  ██║██╔══██╗██╔══██╗    ██╔════╝██║     ██╔══██╗██╔══██╗██╔══██╗
    ██║   ███████║██╔██╗ ██║██║  ██║███████║    ██║     ██║     ███████║██████╔╝███████║
    ██║   ██╔══██║██║╚██╗██║██║  ██║██╔══██║    ██║     ██║     ██╔══██║██╔══██╗██╔══██║
    ██║   ██║  ██║██║ ╚████║██████╔╝██║  ██║    ╚██████╗███████╗██║  ██║██║  ██║██║  ██║
    ╚═╝   ╚═╝  ╚═╝╚═╝  ╚═══╝╚═════╝ ╚═╝  ╚═╝     ╚═════╝╚══════╝╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝
                         >>> PRESS START TO PAY YOUR CUOTA <<<
```

</div>

---

## 📜 Lore (el problema)

En México, **1 de cada 5 adultos participa en tandas** (20 %, *ENIF 2024*, CNBV, Reporte de resultados p. 30). Es el segundo "producto" de ahorro informal más usado del país, solo detrás de guardar dinero en casa.

Pero toda tanda tiene el mismo **jefe final** 👹: *el tandero que guarda el dinero*. Se atrasa, desaparece, revende lugares o empieza el clásico *"yo sí te pagué"*.

## ⚔️ El power-up (la solución)

> **Cada cuota viaja por CoDi directo a la CLABE de quien le toca recibir. Nadie la custodia. Todos ven el marcador.**

| 🕹️ Mecánica | Qué pasa |
|---|---|
| 🎯 **QR CoDi con `bankAccountId`** | El QR de tu cuota liquida **directo a la cuenta del receptor de la ronda** (modo `direct`). Sin concentración: el dinero nunca pasa por una cuenta del proyecto. |
| 🛡️ **Webhook firmado** | Standard Webhooks verificado sobre el **cuerpo crudo**, ±5 min, y luego **confirmado con `GET /transaction/{id}`** antes de acreditar. |
| 🔁 **Anti-doble-golpe** | Un `transactionId` solo acredita **una** cuota; webhooks repetidos = `duplicate`; escrituras condicionales en DynamoDB. |
| 📖 **Libro público (el marcador)** | Quién pagó, cuándo y con qué clave de rastreo. **Sin teléfonos, sin CLABEs, nombres abreviados.** |
| 🟢 **Auto-refresh** | Pagas desde tu app bancaria y tu fila **se pone verde sola**. 🎉 |
| 🔔 **Recordatorios push CoDi** | Cada 24 h si tu cuota vence o ya venció. |
| 🧮 **Conciliación** | Si un webhook se pierde, el sistema lo recupera consultando a Pey. |
| ⭐ **Puntaje de confianza** | Pagos a tiempo / pagos hechos. Tu reputación de jugador. |
| ✅ **"Recibí"** | El receptor confirma → se cierra la ronda → **next level**. |
| 🗝️ **Continue? (reenviar acceso)** | ¿Alguien cambió de cel? Quien organiza toca **Reenviar acceso** y le manda un link nuevo; el acceso viejo muere. Tu acceso dura toda la tanda. |

**Lo que NO hace (y es su superpoder):** no guarda dinero, no presta, no cobra intereses, no es banco. Orquesta cobros CoDi y deja evidencia.

---

## 🗺️ Mapa del mundo (arquitectura)

```
 📱 Navegador (HTML estático, CloudFront HTTPS) ──► API Gateway ──► λ API ───────┐
 🏦 Pey (webhook firmado) ──► /webhooks/pey ─────────────────────► λ Webhook ────┼──► 🗄️ DynamoDB (tabla única + GSI1)
 ⏰ EventBridge (cada hora) ─────────────────────────────────────► λ Reminders ──┘
 🔐 Secrets Manager (PEY_API_KEY, whsec, APP_SECRET)     λ ──► api.pey.mx (QR · push · cuentas · transacciones)
 🛒 WooCommerce (plugin CoDi) ──► /orders ──► λ API (orders_core)
```

**Stack:** Python 3.12 (solo stdlib + boto3 en runtime) · AWS CDK · Lambda · API Gateway · DynamoDB · EventBridge · Secrets Manager · CloudWatch Alarms · S3 + CloudFront · front vanilla JS (cero dependencias, QR encoder propio) · plugin PHP WooCommerce (HPOS + checkout de bloques).

---

## 🏆 Fases del plan (Level Select)

| Nivel | Fase | Boss / reto | Estado |
|:-:|---|---|:-:|
| **1-1** | 🧭 Contrato Pey | Comparar el cliente línea por línea con el OpenAPI oficial (`docs.pey.mx/openapi.json`) | ✅ Cleared |
| **1-2** | 🛡️ Backend blindado | Validaciones, tokens con expiración/rotación, rate limit, logs sin PII, GSI sin Scan, carreras e idempotencia, tanda de **12 jugadores** de punta a punta | ✅ Cleared |
| **1-3** | 🎨 Front móvil | App bonita, accesible, anti-XSS, QR propio, auto-refresh, e2e en Playwright | ✅ Cleared |
| **1-4** | 🏗️ Infra y CI | CDK con IAM mínimo, 9 alarmas, logs, web HTTPS, Makefile, deploy guiado, GitHub Actions | ✅ Cleared |
| **2-1** | 🛒 Bounty WordPress | Plugin WooCommerce CoDi probado en **WordPress real (Docker)**: 18/18 e2e + 48/48 PHP | ✅ Cleared |
| **2-2** | 🎬 Entrega y video | Descripción ≤500, instrucciones ≤1000, guion 2:40, subtítulos, motion renderizado | ✅ Cleared |
| **2-3** | 🕵️ Security boss | Revisión independiente adversaria (agente G) | ✅ ver `docs/15` |
| **2-4** | 🧱 Bonus stage | WAF con límite por IP, CSP como cabecera en CloudFront, recuperar acceso, CI en Node 24 | ✅ Cleared |
| **3-1** | 💰 **Cobro real** | QR de $0.01 pagado desde app bancaria → webhook firmado verificado en AWS | ✅ Cleared |
| **3-2** | ☁️ **Deploy** | AWS `us-east-1` con CloudFront HTTPS, WAF y secretos | ✅ Cleared |
| **3-3** | 🎥 **Grabación** | Cobro CoDi real en pantalla (jueves) | 🔒 Necesita a Saul |
| **👑** | 🚀 **Envío** | Meta: sábado 12 dic (cierre oficial: **mar 15 dic, 23:59 CDMX**) | ⏳ |

> 🧾 Detalle de lo hecho, lo verificado y lo bloqueado en **[STATUS.md](STATUS.md)**. Decisiones en **[docs/DECISIONS.md](docs/DECISIONS.md)**.

---

## 🖼️ Screenshots (gameplay)

<div align="center">

| Pagar mi cuota | ¡Pagada! | Libro público |
|:-:|:-:|:-:|
| <img src="docs/screenshots/mobile-06-pagar-qr.png" width="230"> | <img src="docs/screenshots/mobile-07-pagado-celebracion.png" width="230"> | <img src="docs/screenshots/mobile-11-libro-publico-visitante.png" width="230"> |

| Plugin WooCommerce: QR en checkout | Admin con notas de pago |
|:-:|:-:|
| <img src="code/bounty-woocommerce/screenshots/02-order-pay-qr.png" width="360"> | <img src="code/bounty-woocommerce/screenshots/08-admin-pedido-notas.png" width="360"> |

</div>

*(Capturas del entorno local con el backend real en memoria y Pey simulado: dice "Modo desarrollo" en pantalla.)*

---

## 🕹️ Cómo jugar (quick start)

### 1. Insert coin: pruebas
```bash
make venv
```
```bash
make test
```
`make help` lista todo: `test`, `synth`, `deploy`, `deploy-guided`, `destroy`, `web-local`, `lint`, `zip`…

### 2. Modo práctica: el front con backend simulado
```bash
python3 code/web/dev/mock_server.py
```
Abre http://127.0.0.1:8787 → **Crear tanda** → únete con 3 jugadores → **Iniciar** → **Pagar mi cuota** → en 5 s la fila se pone verde sola 🟢 → **Recibí** → ronda 2.

E2E automático (móvil y escritorio, con capturas):
```bash
code/backend/.venv/bin/pip install playwright && code/backend/.venv/bin/python -m playwright install chromium
```
```bash
code/backend/.venv/bin/python code/web/dev/e2e_test.py
```

### 3. Modo historia: deploy real (lo hace Saul)
```bash
make deploy-guided
```
El script verifica herramientas y credenciales, hace bootstrap si hace falta, despliega, pide los secretos con entrada oculta (nunca a archivo) y te dice cómo crear el webhook en Pey. Runbook completo en [docs/06-arquitectura.md](docs/06-arquitectura.md).

### 4. Side quest: WordPress + WooCommerce
Instrucciones reproducibles (Docker local y AWS) en [docs/09-bounties.md](docs/09-bounties.md). Zip instalable: `code/bounty-woocommerce/pey-codi-gateway.zip`.

---

## 🧰 Inventario (estructura)

| 📁 Carpeta | 🎒 Qué trae |
|---|---|
| `code/backend/tanda_core/` | Lógica pura: cliente Pey, webhooks, validación, seguridad, logs sin PII, repo (memoria + DynamoDB), servicio de tandas |
| `code/backend/orders_core/` | Órdenes para la bounty: QR por pedido, expiración, `paid_late`, reporte por tienda, idempotencia por referencia |
| `code/backend/handlers/` | Lambdas: `api`, `webhook`, `reminders`, `orders_api` |
| `code/backend/infra/` | Stack CDK (Python) |
| `code/backend/tests/` | pytest en memoria **y** DynamoDB (moto) + síntesis CDK + pruebas adversarias |
| `code/web/` | App móvil-primero (vanilla JS, CSP estricta, QR propio) + `dev/` mock y e2e |
| `code/bounty-woocommerce/` | Plugin `pey-codi-gateway` v0.2.0, tests PHP, entorno Docker y e2e |
| `submission/` | Textos para el formulario + contador de palabras |
| `video/` | Motion graphics (`scenes.html` → MP4), guion de voz, subtítulos `.srt`, lista de tomas |
| `docs/` | Investigación, API Pey verificada, arquitectura/runbook, estrategia, plan, bounties, seguridad, preguntas abiertas |

---

## 🔐 Reglas del juego (seguridad)

- 🚫 Nunca se guardan ni imprimen `PEY_API_KEY`, `whsec_` ni `APP_SECRET`. `.env` está en `.gitignore`.
- 🙈 Libro público y logs **sin teléfonos ni CLABEs** (ni siquiera la CLABE del pagador que manda Pey en el webhook).
- 💰 Dinero siempre en **centavos enteros**.
- 🧯 Pey no tiene sandbox ni idempotency key → **nunca** se reintenta un POST a ciegas; si el resultado es incierto, se concilia con GET.
- 🧪 Pruebas con dinero real: solo $0.01 y con `--yes` explícito.

## 🧾 Honestidad (save point)

Todo está probado **localmente** (pytest, moto, Playwright, WordPress en Docker). **Aún no se ha ejecutado contra Pey ni AWS reales**: eso es lo primero de la lista *NECESITA HUMANO* en [STATUS.md](STATUS.md). Lo no verificado está marcado con ⚠️ en `docs/`.

<div align="center">

### 🏁 *Sin custodia. Sin banco nuevo. Solo CoDi.* 🏁

**GG WP** 🎮

</div>
