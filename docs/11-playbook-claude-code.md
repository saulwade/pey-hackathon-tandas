# 11 · Playbook para trabajar con Claude Code

1. Descomprime el kit y abre la carpeta raíz en Claude Code: `cd pey-hackathon-kit && claude`.
2. Claude Code lee `CLAUDE.md` automáticamente (contexto, reglas, comandos).
3. Empieza con `prompts/00-arranque.md`; sigue el plan por día en `prompts/`.
4. Reglas de trabajo: tests antes de tocar lógica; no cambiar `tanda_core/` sin correr `pytest`; no inventar endpoints: contrastar con `https://docs.pey.mx/openapi.json`.
5. Comandos útiles: `cd code/backend && pytest -q` · `cd infra && cdk synth` · `python3 scripts/smoke_pey.py --yes`.
6. Qué pedirle a Claude Code en cada etapa: ver `prompts/`.
7. Dile siempre "si algo no está verificado, márcalo; no lo supongas".
