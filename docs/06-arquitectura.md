# 06 · Arquitectura, despliegue y runbook

```
 Navegador ──► CloudFront (HTTPS, OAC) ──► S3 privado (code/web + config.js)      [opcional: WEB=true]
     │
     └──fetch──► API Gateway (REST, stage prod, 20 rps / ráfaga 40)
                   ├─ /webhooks/pey (POST) ──► Lambda Webhook ─┐
                   └─ /{proxy+} (ANY)      ──► Lambda API     ├──► DynamoDB (tabla única + GSI1, TTL, PITR)
 EventBridge (cada hora) ──────────────────► Lambda Reminders ┘
 Lambdas ──► Secrets Manager (PEY_API_KEY, PEY_WEBHOOK_SECRET, APP_SECRET) · api.pey.mx
 CloudWatch: 9 alarmas ──► SNS (opcional, correo por -c alarm_email=...)
```

- **Código**: `code/backend/tanda_core` (lógica pura, stdlib) + `orders_core` + `handlers/` (Lambdas delgadas) + `infra/` (CDK Python).
  El zip de las Lambdas solo lleva `tanda_core/`, `orders_core/` y `handlers/` (excluye tests, infra, scripts, `.env`, caches).
- **Lambdas**: Python 3.12, arm64, 256 MB; API y webhook 25 s, reminders 120 s. Logs en log groups explícitos con retención de **14 días**.
- **Tabla única** `pk/sk`: `TANDA#id` → `META`, `MEMBER#id`, `ROUND#nn`, `CONTRIB#nn#memberId`, `EVENT#ts#rand`; `WEBHOOK#id`, `TX#id` (idempotencia).
  **GSI1** (`gsi1pk`/`gsi1sk`, proyección ALL) para tandas por estado: `TANDA_STATUS#<status>` / `<created>#<id>`. Atributo `ttl` habilitado (rate limiting, ítems efímeros).
  La tabla tiene `RemovalPolicy.RETAIN`: **`cdk destroy` no borra el libro de pagos**.
- **Autenticación**: token por miembro `v1.<exp>.<gen>.<hmac>` (HMAC-SHA256 con `APP_SECRET`, vigencia 90 días, rotable con `POST /tandas/{id}/members/{mid}/token`; rotar invalida los anteriores) en `X-Member-Token` + `X-Member-Id`. Límite de intentos con contadores atómicos + TTL en DynamoDB (429). Para producción: OTP.
- **Tests**: `make test` corre la suite en memoria, contra DynamoDB simulado (moto) y una prueba de síntesis del stack (`tests/test_infra.py`). CI (`.github/workflows/ci.yml`) corre pytest, `cdk synth` sin credenciales, `php -l` del plugin y shellcheck.

### IAM (mínimo privilegio)
| Lambda | DynamoDB (tabla + `index/*`) | Scan | Secrets Manager |
|---|---|---|---|
| API | GetItem, BatchGetItem, Query, ConditionCheckItem, PutItem, UpdateItem | no | GetSecretValue, DescribeSecret (solo este secreto) |
| Webhook | igual | sí, transitorio* | igual |
| Reminders | igual | sí, transitorio* | igual |

\* `repo.py` ya consulta GSI1 (sin Scan), así que por defecto **ninguna Lambda tiene `dynamodb:Scan`**; `-c legacy_scan=true` solo existe como escape. Sin `DeleteItem`, sin `Action: "*"`, sin `Resource: "*"` (única excepción: la invalidación de CloudFront que crea `BucketDeployment` de CDK).

### Contexto CDK (`-c clave=valor`)
| Clave | Default | Efecto |
|---|---|---|
| `web` | `false` en CDK, **`true` en el Makefile** | S3 privado + CloudFront HTTPS con OAC; sube `code/web` y genera `config.js` con `window.TANDA_CONFIG.apiBase` |
| `alarm_email` | — | Crea SNS topic y suscribe el correo (hay que confirmar el correo que llega) |
| `max_amount` | `5000` | `PEY_MAX_AMOUNT_MXN`: tope por cobro. Usa `1` mientras pruebas |
| `reserved_concurrency` | — | Concurrencia reservada para API y webhook. **No usar en cuentas nuevas** (límite de 10 por cuenta: el deploy falla) |
| `legacy_scan` | `false` | `true` vuelve a dar `dynamodb:Scan` (no necesario) |

> Ojo: usa siempre el mismo `WEB`. Desplegar con `WEB=false` después de `WEB=true` **borra** el CloudFront y el bucket del front.

---

## Runbook

### 1. Despliegue paso a paso
Requisitos: AWS CLI v2 con credenciales de una cuenta de prueba, Node 20+, Python 3.12.
```bash
make venv                 # code/backend/.venv + requirements-dev.txt
make test                 # todo en verde
make synth                # sintetiza sin cuenta (revisa code/backend/infra/cdk.out)
make deploy-guided        # RECOMENDADO: scripts/deploy.sh (identidad, bootstrap, deploy, Outputs, secretos)
# o manual:
npx -y aws-cdk@2 bootstrap aws://<CUENTA>/us-east-1     # una vez por cuenta/región
make deploy ALARM_EMAIL=tu@correo.mx MAX_AMOUNT=1        # pide escribir "si"
```
Outputs (también en `code/backend/infra/cdk.out/outputs.json`): `ApiUrl`, `ApiBase`, `WebhookUrl`, `SecretArn`, `TableName`, `WebUrl` (si WEB=true), `AlarmTopicArn` (si hay correo), y `ApiFnName`/`WebhookFnName`/`RemindersFnName` + `*LogGroup`.

Después del deploy:
1. **Secretos**: `scripts/deploy.sh` (paso 7) los pide con entrada oculta. A mano, sin dejar el secreto en el historial ni en archivos:
   ```bash
   SECRET_ARN=<SecretArn>
   read -rs -p "PEY_API_KEY: " K1; echo; read -rs -p "PEY_WEBHOOK_SECRET: " K2; echo; read -rs -p "APP_SECRET: " K3; echo
   printf '%s\n%s\n%s\n' "$K1" "$K2" "$K3" \
     | python3 -c 'import sys,json; a,b,c=sys.stdin.read().split("\n")[:3]; print(json.dumps({"PEY_API_KEY":a,"PEY_WEBHOOK_SECRET":b,"APP_SECRET":c}))' \
     | aws secretsmanager put-secret-value --secret-id "$SECRET_ARN" --secret-string file:///dev/stdin >/dev/null
   unset K1 K2 K3
   ```
   `APP_SECRET` aleatorio: `python3 -c 'import secrets; print(secrets.token_urlsafe(32))'` (cópialo directo al prompt).
2. **Webhook en Pey**: en el panel crea el webhook apuntando a `WebhookUrl` (eventos `codi.qr.payment_received`, `codi.pn.payment_received`, `bank.account.updated`). Copia el `whsec_...` y cárgalo (paso 1).
3. **Front**: si `WEB=true`, ya está en `WebUrl` y `config.js` trae la URL de la API (el front debe leer `window.TANDA_CONFIG.apiBase`; si aún no, edita `API_BASE` en `code/web/index.html` con el output `ApiBase` y corre `make web`).
4. **Humo**: `curl -s <ApiBase>/health`.
5. **$0.01 real**: `PEY_API_KEY=... python3 code/backend/scripts/smoke_pey.py --yes --poll 60` y paga el QR desde tu app bancaria.

### 2. Rotación de secretos
1. Rota en el origen (Pey: nueva API key / nuevo webhook secret).
2. Carga el valor con `bash scripts/deploy.sh` (puedes saltar el deploy contestando "n" hasta el paso 7… o usa el bloque `read -s` de arriba). Enter deja el valor actual.
3. Las Lambdas cachean el secreto en memoria: fuerza entornos nuevos (el script ya lo hace):
   ```bash
   for f in <ApiFnName> <WebhookFnName> <RemindersFnName>; do
     aws lambda update-function-configuration --function-name "$f" --description "rotado $(date -u +%FT%TZ)" >/dev/null; done
   ```
4. Cambiar `APP_SECRET` **invalida todos los tokens de miembro** (y de tiendas del plugin): solo si se filtró.
5. Durante la rotación del `whsec_`, los webhooks firmados con el secreto viejo darán 401 (alarma `WebhookRejectedAlarm`); Pey reintenta y la conciliación horaria recupera pagos.

### 3. Ver logs
```bash
aws logs tail <ApiFnLogGroup> --follow --since 15m
aws logs tail <WebhookFnLogGroup> --since 1h --filter-pattern ERROR
aws logs tail <RemindersFnLogGroup> --since 3h
```
Los nombres salen en `outputs.json` (`ApiFnLogGroup`, etc.). Retención: 14 días. Los logs no deben contener teléfonos, CLABEs ni secretos.

### 4. No llegan webhooks (o la alarma `WebhookFailedAlarm`/`WebhookRejectedAlarm` suena)
1. ¿El webhook en Pey apunta exactamente a `WebhookUrl` (incluye `/prod/webhooks/pey`)?
2. 401/4xx (`WebhookRejectedAlarm`): el `PEY_WEBHOOK_SECRET` no coincide → recárgalo y reinicia Lambdas (sección 2).
3. 5xx (`WebhookFailedAlarm`): error transitorio (p.ej. `GET /transaction/{id}` falló). Pey reintenta; revisa logs del webhook.
4. **Conciliación**: la Lambda Reminders corre cada hora y concilia la ronda activa contra `list_qr_transactions` de Pey. Para forzarla ya:
   ```bash
   aws lambda invoke --function-name <RemindersFnName> /dev/stdout
   ```
   Devuelve `{"bank_synced": n, "reminders": n, "reconciled": n}`. Un pago solo se acredita una vez (ítem `TX#id`), así que reintentar es seguro.
5. Para la demo en vivo, plan C: `python3 code/backend/scripts/simulate_webhook.py` (firma local, solo contra entorno de prueba).

### 5. Una Lambda falla (`*ErrorsAlarm`, `Api5xxAlarm`)
1. `aws logs tail <LogGroup> --since 30m` y busca el traceback.
2. ¿Secreto con `CAMBIAR`? → carga secretos. ¿`AccessDeniedException` de DynamoDB? → falta una acción IAM (avisar a infra).
3. Timeouts → Pey lento; el API devuelve 5xx y el front debe reintentar GET (nunca POST de cobro a ciegas: Pey no tiene idempotency key).
4. `*ThrottlesAlarm` → se alcanzó la concurrencia de la cuenta; revisa tráfico anómalo o pide aumento de cuota. El stage limita a 20 rps / ráfaga 40.
5. Corregido el código: `make deploy` (solo cambia las Lambdas; la tabla no se toca).

### 6. Revertir / destruir
- Revertir código: `git checkout <commit-bueno> -- code/backend && make deploy`. CloudFormation revierte solo si el deploy falla.
- Ver qué cambiará: `make diff`.
- Destruir: `make destroy` (pide "si"). Borra Lambdas, API, secreto (con ventana de recuperación de 7–30 días de Secrets Manager), front y logs. **La tabla se conserva**; bórrala a mano solo si estás seguro:
  `aws dynamodb delete-table --table-name <TableName>` (PITR permite restaurar a otra tabla mientras exista).

### 7. Alarmas
| Alarma | Métrica | Umbral | Qué significa |
|---|---|---|---|
| `ApiErrorsAlarm` / `WebhookErrorsAlarm` / `RemindersErrorsAlarm` | `AWS/Lambda Errors` | ≥1 en 5 min | Excepción no controlada en la Lambda |
| `ApiThrottlesAlarm` / `WebhookThrottlesAlarm` / `RemindersThrottlesAlarm` | `AWS/Lambda Throttles` | ≥1 en 5 min | Sin concurrencia disponible |
| `Api5xxAlarm` | `AWS/ApiGateway 5XXError` (todo el API) | ≥3 en 5 min | La API responde errores de servidor |
| `WebhookFailedAlarm` | `5XXError` de `POST /webhooks/pey` | ≥1 en 5 min | Webhook no procesado; Pey reintenta; conciliar |
| `WebhookRejectedAlarm` | `4XXError` de `POST /webhooks/pey` | ≥3 en 15 min | Firma inválida: secreto `whsec_` incorrecto o tráfico ajeno |

Datos faltantes = OK (no hay tráfico, no hay alarma). Con `alarm_email` llegan correos de ALARM y de OK.

### 8. Costos estimados (ESTIMACIÓN, us-east-1, tráfico de demo)
| Servicio | Aprox. al mes |
|---|---|
| Lambda (3 funciones, arm64) | ~US$0 (capa gratuita) |
| API Gateway REST | US$3.50 por millón de solicitudes → centavos |
| DynamoDB on-demand + PITR | centavos |
| Secrets Manager (1 secreto) | ~US$0.40 |
| CloudWatch: 9 alarmas + métricas detalladas del webhook + logs | ~US$1–3 |
| S3 + CloudFront (WEB=true) | centavos (capa gratuita de CloudFront) |
| WAF (límite por IP, G-8; `-c waf=false` lo quita) | ~US$6 (5 por Web ACL + 1 por regla + US$0.60 por millón) |
| **Total** | **~US$8–11/mes** con tráfico de hackatón (~US$2–5 sin WAF) |
Sin verificar contra la calculadora de AWS; precios sujetos a cambio. Pon una alerta de presupuesto en Billing si la cuenta es personal.

### 9. Checklist del día de la demo
- [ ] `make test` en verde y `make synth` sin errores en la rama que se presenta.
- [ ] `make diff` sin cambios inesperados; último `make deploy` hecho **antes** del día (CloudFront tarda ~5–10 min).
- [ ] Secretos cargados (ningún `CAMBIAR`), Lambdas reiniciadas tras cargarlos.
- [ ] `curl <ApiBase>/health` → 200; `WebUrl` abre por HTTPS en el celular.
- [ ] Webhook de Pey activo apuntando a `WebhookUrl`; un pago real de $0.01 llegó y se acreditó (ver ledger público).
- [ ] `MAX_AMOUNT` bajo (p.ej. 1–50 MXN) durante la demo.
- [ ] Correo de alarmas confirmado; ninguna alarma en ALARM (`aws cloudwatch describe-alarms --state-value ALARM`).
- [ ] Terminal con `aws logs tail <WebhookFnLogGroup> --follow` abierta (sin mostrar secretos en pantalla).
- [ ] Plan B: `simulate_webhook.py` listo y la conciliación manual (`aws lambda invoke` Reminders).
- [ ] Ningún teléfono ni CLABE completa en pantalla ni en el ledger público.

## Qué NO está probado (sé honesto en la declaración)
Nunca se ejecutó contra Pey ni contra AWS real (`cdk deploy` pendiente; solo `cdk synth` y pruebas de síntesis); el front-end estático no se probó en navegador; el formato de `qrImage` y el payload de `bank.account.updated` son supuestos; `aws secretsmanager put-secret-value --secret-string file:///dev/stdin` está documentado pero no se ejecutó.
