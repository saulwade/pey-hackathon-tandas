# Kit Hackatón México 2026 (Pey) — Tanda Clara

Contenido listo para abrir con Claude Code (`claude` en esta carpeta).

| Carpeta | Qué hay |
|---|---|
| `docs/` | 14 documentos: info del hackatón, competencia, API Pey, datos, producto, arquitectura, estrategia, **plan de 6 días**, bounties, legal, playbook, fuentes, preguntas abiertas, **demo con motion graphics (14)** |
| `code/backend/` | Python: lógica, Lambdas, CDK, scripts, **42 tests que pasan** |
| `code/bounty-woocommerce/` | Plugin WooCommerce (CoDi) para la bounty de WordPress, con zip instalable (sin probar en WP real) |
| `video/motion/` | Motion graphics del demo (46 s, textos editables, render a MP4 en ~1 min) + preview ya renderizado |
| `code/web/` | Front-end estático inicial (sin probar en navegador) |
| `prompts/` | Prompts por día para Claude Code |
| `CLAUDE.md` | Contexto y reglas para Claude Code |

## Empieza en 3 pasos
1. **Hoy/lunes: obtén tu API key de Pey y registra las CLABEs** (tarda hasta 5 días hábiles).
2. `cd code/backend && pip install -r requirements-dev.txt && pytest -q`
3. Abre `prompts/00-arranque.md` en Claude Code.

## Honestidad
Nada se ha ejecutado contra Pey ni AWS reales. Lo no verificado está marcado con ⚠️ en `docs/`.
