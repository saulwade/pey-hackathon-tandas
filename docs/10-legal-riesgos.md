# 10 · Legal y riesgos (no es asesoría legal)

No soy abogado; esto es una lista de preguntas a resolver, no conclusiones.
- **Custodia / captación**: el diseño evita custodiar dinero (CoDi directo a la cuenta del receptor). Sigue siendo prudente no usar la palabra "ahorro garantizado" ni prometer rendimientos.
- **Registro de CLABEs de terceros bajo tu API key**: ¿Pey lo permite? ¿Con qué KYC? **Pregunta a Pey.**
- **Fintech / Ley Fintech**: operar como intermediario puede requerir autorización; consulta con un abogado antes de lanzar en producción abierta (para el hackatón, un demo con tu equipo es lo razonable).
- **Datos personales (LFPDPPP)**: se piden nombre, celular y CLABE parcial (solo últimos 4 dígitos guardados; la CLABE completa se envía a Pey y no se almacena). Aviso de privacidad y consentimiento explícito (ya hay `consent`).
- **Dinero real en el demo**: usa montos pequeños y cuentas del equipo; la API no tiene sandbox y los $0.01 no se devuelven.
- **Seguridad**: nunca subas `PEY_API_KEY`/`whsec` a git; usa Secrets Manager; el cliente trae tope `PEY_MAX_AMOUNT_MXN`.
