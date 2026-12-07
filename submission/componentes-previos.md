<!-- NOTA PARA SAUL: el único [CONFIRMAR] depende de quiénes sean los integrantes finales.
Si usaste un editor de video con plantillas, música o recursos de terceros, agrégalo a la tabla. -->

# Declaración de componentes previos · Tanda Clara

## Código del proyecto

- Todo el código y la documentación del repositorio (backend en Python, infraestructura CDK, front-end web, pruebas, scripts, plugin de WooCommerce, app de Shopify, pitch deck y video de motion graphics) se generó **a partir del 6 de diciembre de 2026**, dentro del periodo del evento (14 de noviembre al 12 de diciembre de 2026).
- Se generó **con asistencia de IA (Claude, de Anthropic)**, que las bases del hackatón permiten, bajo la dirección y revisión del equipo.
- La integración con CoDi/Pey (QR, push, cuentas bancarias, transacciones y webhooks) se construyó durante el evento, a partir de la documentación pública de Pey (https://docs.pey.mx/openapi.json).
- El generador de QR y los íconos del front-end son propios; la interfaz usa las fuentes del sistema (sin fuentes ni CDNs externos).
- No reutilizamos código propio ni de terceros escrito antes del evento. [CONFIRMAR CON LOS INTEGRANTES: que nadie aportó código, plantillas o diseños hechos antes del 14 nov 2026].

## Librerías y herramientas de terceros (código abierto, sin modificar)

| Uso | Librería / herramienta |
|---|---|
| Runtime de Lambda | Biblioteca estándar de Python y **boto3** (AWS SDK, incluido en el runtime de Lambda) |
| Infraestructura | **aws-cdk-lib** y **constructs** (AWS CDK en Python) |
| Pruebas | **pytest**, **moto** (DynamoDB simulado) y **standardwebhooks** (librería oficial, usada solo para comprobar que nuestra verificación de firmas coincide) |
| Pruebas de UI y render del video | **playwright** (Chromium sin interfaz) |
| Plugin de WordPress | API pública de **WordPress** y **WooCommerce** (sin librerías adicionales) |
| App de Shopify | API pública de **Shopify** |
| Video y pitch deck | **ffmpeg** (MP4), **pptxgenjs** (archivo `.pptx`), **Pillow** (recorte de capturas) |

## Servicios externos

- **Pey** (API de cobros CoDi) y **CoDi / Banxico** como red de pagos.
- **Amazon Web Services**: API Gateway, Lambda, DynamoDB, Secrets Manager, EventBridge, S3 + CloudFront (front-end) y WAF.
- **WhatsApp**: para compartir la invitación, los recordatorios y el mensaje de "¿quién falta?".

## Datos

- Cifra de mercado citada: CNBV (2025), *Encuesta Nacional de Inclusión Financiera (ENIF) 2024: Reporte de resultados*, p. 30.
- Las tandas de ejemplo usan nombres del equipo o ficticios; no hay datos personales de terceros.
