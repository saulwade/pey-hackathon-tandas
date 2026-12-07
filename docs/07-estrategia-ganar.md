# 07 · Estrategia para ganar

## Puntaje objetivo (cómo sumar en cada criterio)
- **CoDi/Pey 30%**: muestra QR **con `bankAccountId`** (liquidación directa), push de recordatorio, webhook firmado verificado, confirmación vía GET, conciliación. Dilo en el video con una captura de la clave de rastreo.
- **Impacto 25%**: dato ENIF + fraudes de tandas + "sin custodia". Cita fuentes (doc 04).
- **Ejecución 15%**: demo público estable, tests (`547 passed`), instrucciones de prueba reproducibles, CDK desplegable.
- **UX 15%**: un solo flujo: abrir link → ver libro → "Pagar mi cuota" → QR → se pone verde sola.
- **Originalidad 15%**: tanda sin custodia con libro público.

## Guion del video (≤3 min)
1. **0:00–0:20** Problema: "En una tanda, alguien guarda tu dinero." Una cifra + un caso de fraude.
2. **0:20–0:45** Solución en una frase + pantalla del libro de una tanda de 3 personas.
3. **0:45–1:50** **Cobro real en vivo**: Persona B genera QR → paga desde su app bancaria → la fila cambia a "pagada" en segundos con clave de rastreo → la ronda se marca "fondeada".
4. **1:50–2:20** Receptora toca "Recibí" → siguiente ronda se abre. Muestra el recordatorio push CoDi.
5. **2:20–2:50** "Cómo funciona por dentro": multi-CLABE, webhook firmado, idempotencia, conciliación (un diagrama, 10 s).
6. **2:50–3:00** Cierre: "Sin custodia. Sin banco nuevo. Solo CoDi."
**Graba el cobro real con $0.01–$1** y deja el plan B (video pregrabado) por si falla el webhook en vivo.

## Borrador de descripción (≤500 palabras) — ajustar con tus datos
> **Tanda Clara** convierte la tanda, el ahorro grupal más usado en México, en un proceso verificable sin custodia. [Problema: una persona junta el dinero; riesgo de fraude, atrasos y disputas.] En Tanda Clara cada integrante registra su CLABE en Pey y cada cuota se cobra con un QR CoDi que liquida **directamente a la cuenta de quien recibe esa ronda** (`bankAccountId`). Un webhook firmado (Standard Webhooks) marca la cuota como pagada tras confirmarla con la API; un libro público muestra quién pagó, cuándo y con qué clave de rastreo, sin exponer teléfonos ni CLABEs. Recordatorios por push CoDi, conciliación automática y puntaje de confianza completan el flujo. Arquitectura: AWS CDK (Python), Lambda, API Gateway, DynamoDB. [Impacto con datos ENIF…] [Qué se construyó durante el hackatón…]

## Declaración de componentes previos (plantilla)
"Todo el código del repositorio se escribió durante el evento (14 nov–12 dic 2026) por [equipo], con asistencia de IA (Claude). Librerías: boto3, aws-cdk-lib (infra), pytest/moto/standardwebhooks (tests). Sin componentes previos propietarios." **Ajusta a la verdad.**

## Instrucciones de prueba (≤1000 palabras) — estructura
1. URL del demo. 2. Tanda de ejemplo precargada (ID). 3. Cómo generar un QR de $1 y pagarlo (o usar el video). 4. Qué debe verse. 5. Cómo correr tests (`pytest`, 547 pasan). 6. Limitaciones conocidas.

## Errores que te pueden costar el premio
- Demo caído o sin HTTPS. - Video sin cobro real. - Afirmar "no hay competencia". - Datos sin fuente. - No declarar lo que no probaste. - Subir llaves a git.
