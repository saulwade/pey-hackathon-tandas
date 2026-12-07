# 13 · Preguntas abiertas (resolver con Pey / en pey.build)
1. ¿Hay fecha límite de registro/aplicación (vi 10 dic)?
2. ¿Se pueden enviar varias propuestas por equipo? ¿Premio general + bounty a la vez?
3. ¿Se pueden registrar CLABEs de terceros bajo una API key? ¿KYC?
4. ¿Cuál es el payload de `bank.account.updated`?
5. ¿Vigencia máxima de un QR? ¿Formato de `qrImage`?
6. Nombre del parámetro de paginación de transacciones.
7. Requisitos exactos de las bounties Shopify/WordPress.
8. ¿Hay límites de monto o de transacciones por cuenta nueva?
9. Bounties: ¿qué debe hacer exactamente cada proyecto y cuáles son "los estándares"? ¿Se puede ganar general + bounty?
10. "100 lugares generales": ¿qué significan?
11. ¿Pey permite varias integraciones/webhooks por cuenta (Tandas y Órdenes comparten el mismo endpoint, ruteado por `orderId`)?

## Del agente A (contrato Pey, 2026-12-06)
Resuelto con `docs.pey.mx/openapi.json` (v2026-10-20) y docs de webhooks: payload de `bank.account.updated` (#4, solo se envía al pasar a `ACTIVE`; `ERROR` no avisa), formato de `qrImage` (#5, PNG base64 o `null`), paginación (#6, query `nextToken`, respuesta `{items, nextToken|null}`). Siguen abiertas:
- A1. Vigencia **máxima** de `expiration` (QR y push) — el OpenAPI solo da mínimo 360.
- A2. Monto máximo por QR y límites por cuenta nueva/diarios (el push sí: ≤ 1,000,000).
- A3. ¿Cuántos decimales acepta `amount` en QR/push? (asumimos 2; el cliente rechaza más).
- A4. Longitud máxima de `concept` en push (QR = 40; usamos ≤40 en ambos).
- A5. ¿Un 503 (`SERVICE_UNAVAILABLE`/`FLAGS_UNAVAILABLE`) o 429 en POST garantiza que NO se procesó? (el cliente reintenta 503 una vez).
- A6. Política de reintentos de webhooks de Pey (número, duración, backoff) y tolerancia de reloj esperada.
- A7. ¿`datePaid`/`dateCreated` de `GET /transaction` también son segundos? (webhook dice segundos explícitamente).
- A8. ¿Se puede registrar la CLABE de un tercero (persona distinta del titular de la API key) y qué KYC aplica? (relacionado con #3).
- A9. ¿Hay algún webhook o estado para QR expirado/cancelado? No existe en la doc.
