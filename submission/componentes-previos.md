<!-- NOTA PARA SAUL: solo dejamos aquí lo que sabemos que es cierto. Revisa cada [CONFIRMAR];
si un punto no aplica, bórralo. No agregues nada que no puedas sostener si un juez pregunta. -->

# Declaración de componentes previos · Tanda Clara

## Código del proyecto

- Todo el código y la documentación del repositorio (backend en Python, infraestructura CDK, front-end web, pruebas, scripts, plugin de WooCommerce y video de motion graphics) se generó **a partir del 6 de diciembre de 2026**, dentro del periodo del evento (14 de noviembre al 12 de diciembre de 2026).
- Se generó **con asistencia de IA (Claude, de Anthropic)**, que las bases del hackatón permiten, bajo la dirección y revisión del equipo.
- La integración con CoDi/Pey (QR, push, cuentas bancarias, transacciones y webhooks) se construyó durante el evento, a partir de la documentación pública de Pey (https://docs.pey.mx/openapi.json).
- No reutilizamos código propio ni de terceros escrito antes del evento. [CONFIRMAR: que ningún integrante aportó código, plantillas o diseños hechos antes del 14 nov 2026].

## Librerías y herramientas de terceros (código abierto, sin modificar)

| Uso | Librería / herramienta |
|---|---|
| Runtime de Lambda | Biblioteca estándar de Python y **boto3** (AWS SDK, incluido en el runtime de Lambda) |
| Infraestructura | **aws-cdk-lib** y **constructs** (AWS CDK en Python) |
| Pruebas | **pytest**, **moto** (DynamoDB simulado) y **standardwebhooks** (librería oficial, usada solo para comprobar que nuestra verificación de firmas coincide) |
| Pruebas de UI y render del video | **playwright** (Chromium sin interfaz) |
| Video | **ffmpeg** (codificación a MP4) |
| [CONFIRMAR] | [Editor de video usado para el corte final, p. ej. CapCut o DaVinci Resolve; grabación de pantalla, p. ej. OBS] |
| [CONFIRMAR] | [Cualquier fuente tipográfica, ícono o recurso gráfico externo usado en el front-end, si aplica] |

## Servicios externos

- **Pey** (API de cobros CoDi) y **CoDi / Banxico** como red de pagos.
- **Amazon Web Services**: API Gateway, Lambda, DynamoDB, Secrets Manager y EventBridge. [CONFIRMAR TRAS DEPLOY: hosting del front-end, p. ej. S3 + CloudFront u otro].

## Datos

- Cifra de mercado citada: CNBV (2025), *Encuesta Nacional de Inclusión Financiera (ENIF) 2024: Reporte de resultados*, p. 30.
- La tanda de ejemplo usa nombres del equipo o ficticios; no hay datos personales de terceros.
