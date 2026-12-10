# CLAUDE.md — Tanda Clara (Hackatón México 2026 · Pey / CoDi)

## Misión
Entregar antes del **mar 15 dic 2026, 23:59 CDMX** (cierre ampliado por Pey; meta interna: enviar el sáb 12 dic) una app que gane el hackatón de Pey: tandas con cuotas CoDi que liquidan directo a la CLABE de quien recibe, libro público, sin custodia. Criterios: CoDi/Pey 30 · impacto 25 · ejecución 15 · UX 15 · originalidad 15.

## Estructura
- `docs/` investigación y plan (empieza por 01, 08, 07).
- `code/backend/tanda_core/` lógica pura (clabe, webhooks, pey_client, models, repo, service).
- `code/backend/handlers/` Lambdas: api, webhook, reminders. `infra/` CDK Python. `scripts/` smoke/simulate/register. `tests/` pytest (620 pasan: memoria + moto + síntesis CDK + adversarias).
- `code/backend/orders_core/` + `/orders` (bounties) · `code/bounty-woocommerce/` plugin PHP v0.2.0 (probado en WordPress+WooCommerce en Docker, e2e 18/18; ver docs/09).
- `video/motion/` motion graphics del demo (`scenes.html` + `render.py`); plan en docs/14.
- `code/web/` front-end estático móvil-primero (probado con Playwright contra el backend real en memoria: `code/web/dev/`).
- `prompts/` prompts por día.

## Comandos
`make help` (test, synth, deploy-guided, web-local, lint, zip) · `cd code/backend && pip install -r requirements-dev.txt && pytest -q` · `cd infra && cdk synth` · `python3 scripts/smoke_pey.py --yes`

## Reglas
1. **Nunca inventes** endpoints o campos de Pey: contrasta con https://docs.pey.mx/openapi.json. Si algo no se pudo verificar, márcalo.
2. Pey **no tiene sandbox ni idempotency key**: no reintentes POST a ciegas; pruebas reales solo con $0.01 y `--yes`.
3. Verifica webhooks sobre el **cuerpo crudo**; confirma pagos con `GET /transaction/{id}` antes de acreditar.
4. Nunca guardes ni imprimas `PEY_API_KEY`, `whsec_` o `APP_SECRET`; no los subas a git. Públicamente solo nombres abreviados: **sin teléfonos ni CLABEs**.
5. Toda modificación a `tanda_core/` va con test; corre `pytest` antes de cada commit. Los tests corren en memoria y en DynamoDB (moto).
6. Dinero siempre en **centavos enteros** internamente.
7. Sin dependencias runtime fuera de stdlib + boto3 (Lambda).
8. Español neutro de México en toda la UI y textos. El usuario se llama "Saul" (sin acento).

## Riesgos conocidos
- CLABEs de Pey tardan hasta 5 días hábiles. **No hay modo `collector`** (Reglas §7: prohibida la concentración de pagos de terceros); para la demo usa la CLABE de prueba `012180015826225713` o la de un integrante ya `ACTIVE`.
- Ya probado contra Pey real ($0.01 + webhook) y desplegado en AWS; falta verificar push CoDi y una tanda con celulares reales.
- Ver `docs/13-preguntas-abiertas.md`, `docs/15-revision-seguridad.md` y `STATUS.md`.
- Contratos entre módulos: `docs/CONTRACTS.md`; decisiones: `docs/DECISIONS.md`.
