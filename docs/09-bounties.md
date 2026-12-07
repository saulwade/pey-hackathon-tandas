# 09 · Bounties Shopify y WordPress

## Lo verificado (pey.build/prizes, 2026-12-06)
- **$60,000 MXN + 12 meses del plan MAX**, una persona/equipo ganador por bounty; **puede quedar desierta**.
- Requisitos técnicos (aplican a ser elegible): **AWS CDK** para desplegar todo, **Lambda + API Gateway en Python**, **DynamoDB** (si guardas datos).
- Cierre 12 dic, anuncio 14 dic.
## Lo NO especificado
Qué debe hacer exactamente el proyecto de cada bounty, entregables y criterios ("los estándares"). Tampoco se dice si un mismo proyecto puede ganar premio general + bounty. **Pregunta al organizador.**

## Qué se incluye en el kit (para hacerlo "a la par")
| Pieza | Ruta | Estado |
|---|---|---|
| Backend de órdenes (crear orden con QR CoDi, estado, webhook firmado, conciliación, auth por tienda) | `code/backend/orders_core/`, rutas `/orders` en `handlers/api.py`, ruteo en `handlers/webhook.py` | **Probado**: 8 tests nuevos (42 en total). Mismo stack CDK que Tanda Clara (ya cumple requisitos técnicos) |
| **Plugin WordPress/WooCommerce** (pasarela CoDi con QR y sondeo de estado) | `code/bounty-woocommerce/pey-codi-gateway/` (+ `.zip` instalable) | Pasa `php -l`. **NO probado en WordPress/WooCommerce real** |
| **Shopify** | — | **No construido.** Una app de pagos de Shopify suele requerir aprobación de Shopify (⚠️ no verificado). Alternativa viable: app personalizada que cree el QR y marque el pedido pagado vía Admin API; pedirle a Claude Code con `prompts/07` |

## Cómo usarlo
1. Despliega el backend (doc 06). Genera el token de tu tienda: `APP_SECRET=... python3 scripts/make_store_token.py mi-tienda`.
2. WordPress con WooCommerce → Plugins → subir `pey-codi-gateway.zip` → WooCommerce → Pagos → CoDi (Pey): pega `ApiUrl`, Store ID y token.
3. Haz un pedido de prueba de $1 y paga el QR desde tu banco (no hay sandbox; el dinero no se devuelve).
4. Seguridad ya considerada: la tienda solo ve sus órdenes; el monto lo decide el servidor; el pedido solo se completa si el backend confirma pago por el total; webhook verificado sobre cuerpo crudo y confirmado con `GET /transaction`.

## Recomendación de tiempo
Prioridad 1: Tanda Clara (jue 10 congelar). Bounty WordPress: ~medio día el miércoles/jueves **después** de que el flujo real de Pey funcione (misma validación sirve para ambos). Shopify solo si el organizador aclara el reto.
