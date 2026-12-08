# 01 · Hackatón México 2026 (Pey) — qué es, reglas, premios, cómo te califican

> Fuente: pey.build, pey.build/prizes, docs.pey.mx (leído 2026-12-06). Lo marcado ⚠️ **NO VERIFICADO** no pude confirmarlo (páginas que fallaron al leerlas): revísalo tú en pey.build antes de depender de ello.

## Qué es
Hackatón en línea de **Pey** (fintech mexicana, API para cobros **CoDi** y pagos). Hay que construir algo que use **CoDi y/o la API de Pey**. La integración CoDi debe construirse **durante el evento**. Se permite usar IA para programar. Mayores de 18.

## Fechas (hora CDMX)
| Hito | Fecha |
|---|---|
| Inicio | 14 nov 2026 |
| **Cierre de entregas** | **15 dic 2026, 23:59** (ampliado; antes 12 dic) |
| Resultados | 19 dic 2026 |
Hoy es **6 dic 2026 (domingo)** → quedan **6 días**. ⚠️ Revisa si hay fecha límite de registro/aplicación (vi mención de 10 dic; no verificado).

## Qué hay que entregar
1. Descripción **≤ 500 palabras**.
2. **Demo público** (URL que cualquier juez pueda abrir).
3. **Video ≤ 3 min** mostrando un **cobro CoDi completo + la reacción del sistema** (esto es lo que más pesa en la percepción del juez).
4. Declaración de **componentes previos** (qué código/librerías ya existían).
5. **Instrucciones de prueba ≤ 1000 palabras** (que el juez pueda reproducir).
6. Lista de integrantes.

## Criterios de calificación
| Criterio | Peso | Qué significa en la práctica |
|---|---|---|
| Uso de CoDi/Pey | **30%** | Uso profundo y correcto: QR, push, webhooks firmados, cuentas bancarias múltiples, conciliación. No basta un QR. |
| Impacto | 25% | Problema real, con datos, usuarios reales posibles. |
| Ejecución | 15% | Funciona de verdad, tests, robustez, deploy público. |
| UX / diseño | 15% | Se entiende en 10 segundos; móvil primero. |
| Originalidad | 15% | No es otro "split bill / POS / colecta". |

## Premios
- 1.º **$60,000** · 2.º **$30,000** · 3.º **$15,000** MXN + visita a Google (pey.build/prizes).
- **Bounties** Shopify y WordPress (pey.build/prizes, releído 2026-12-06): **$60,000 MXN + 12 meses del plan MAX** cada una, ganador único, **puede quedar desierta** si ningún proyecto cumple "los estándares" (no definidos). Requisitos técnicos: **todo desplegado con AWS CDK**, **Lambda + API Gateway con funciones en Python**, **DynamoDB solo si guardas datos**. La página **no especifica el reto, entregables ni criterios**. Ver `09-bounties.md`.
- La página menciona "100 lugares generales" aparte de las bounties (⚠️ no queda claro qué son: ¿cupo de finalistas/participantes?). Aclararlo con el organizador.
- ⚠️ No verifiqué si una misma persona/equipo puede enviar **varias propuestas** ni si se puede ganar premio general + bounty a la vez. **Pregunta al organizador**.

## Estrategia de premios (resumen)
1. Apunta al **premio general** con Tanda Clara (usa CoDi a fondo, originalidad alta).
2. Como la arquitectura ya es **CDK + Lambda Python + DynamoDB**, cumples el requisito técnico de las bounties "gratis"; evalúa un **módulo mínimo** WooCommerce/Shopify solo si sobra tiempo (ver 09).
