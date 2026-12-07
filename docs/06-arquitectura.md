# 06 · Arquitectura y despliegue

```
 Navegador (HTML estático) ──► API Gateway ──► Lambda API  ─┐
 Pey (webhook firmado)  ──► /webhooks/pey ──► Lambda Webhook ├──► DynamoDB (tabla única)
 EventBridge (cada hora) ──────────────────► Lambda Reminders┘      │
                         Secrets Manager (PEY_API_KEY, whsec, APP_SECRET)
 Lambdas ──► api.pey.mx  (QR / push / cuentas / transacciones)
```

- **Código**: `code/backend/tanda_core` (lógica pura, sin dependencias salvo stdlib) + `handlers/` (Lambdas delgadas) + `infra/` (CDK Python).
- **Tests**: 42 pasan localmente (`pytest`), corren la misma suite contra memoria y DynamoDB simulado (moto). El CDK sintetiza sin cuenta AWS.
- **Tabla única** `pk/sk`: `TANDA#id` → `META`, `MEMBER#id`, `ROUND#nn`, `CONTRIB#nn#memberId`, `EVENT#ts#rand`; `WEBHOOK#id`, `TX#id` (idempotencia). `list_active_tandas` usa Scan (OK para hackatón).
- **Autenticación**: token por miembro = HMAC-SHA256(APP_SECRET, "tandaId:memberId") en `X-Member-Token` + `X-Member-Id`. Simple; para producción usar sesiones/OTP.

## Despliegue paso a paso
```bash
cd code/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
pytest -q                      # debe dar 42 passed
npm i -g aws-cdk               # CLI de CDK
aws configure                  # credenciales (cuenta de prueba)
cd infra && cdk bootstrap && cdk deploy
```
Salidas: `ApiUrl`, `WebhookUrl`, `SecretArn`, `TableName`.
1. En Secrets Manager reemplaza los `CAMBIAR` por tu `PEY_API_KEY`, el `whsec_...` (al crear el webhook en Pey) y un `APP_SECRET` aleatorio de 32 bytes.
2. En el panel de Pey crea el webhook apuntando a `WebhookUrl`; copia el secreto.
3. Pon `API_BASE` en `code/web/index.html` y publica el HTML (S3 + CloudFront, Netlify o similar).
4. `PEY_MAX_AMOUNT_MXN` (default 5000) topa cualquier cobro por seguridad; baja a 1 mientras pruebas.

## Prueba con dinero real ($0.01)
`PEY_API_KEY=... python3 scripts/smoke_pey.py --yes --poll 60` y paga el QR desde tu app bancaria.

## Qué NO está probado (sé honesto en la declaración)
Nunca se ejecutó contra Pey ni contra AWS real; el front-end estático no se probó en navegador; el formato de `qrImage` y el payload de `bank.account.updated` son supuestos.
