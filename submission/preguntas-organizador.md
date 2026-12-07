# Mensaje listo para enviar a Pey / organizadores (copiar y pegar)

> Hola, equipo de Pey 👋 Soy Saul, participante del Hackatón México 2026 con el proyecto **Tanda Clara** (tandas con cuotas CoDi que liquidan directo a la CLABE de quien recibe, sin custodia). Tengo unas preguntas para cerrar la entrega del sábado 12:
>
> **Sobre el hackatón**
> 1. ¿Hay fecha límite de registro/aplicación distinta al cierre del 12 dic 23:59?
> 2. ¿Un mismo equipo puede competir por el premio general y por la bounty de WordPress con proyectos (o módulos) distintos, y ganar ambos?
> 3. Bounty WordPress/Shopify: ¿qué debe hacer exactamente el proyecto y cuáles son "los estándares" de evaluación? Nuestro plugin WooCommerce cobra con QR CoDi y el backend está en AWS CDK + Lambda Python + DynamoDB.
> 4. ¿Qué significan los "100 lugares generales" de la página de premios?
>
> **Sobre la API**
> 5. ¿Se pueden registrar CLABEs de terceros (los integrantes de la tanda) bajo una misma API key? ¿Qué KYC aplica?
> 6. ¿Cuál es la vigencia **máxima** de `expiration` en QR y push?
> 7. ¿Hay monto máximo por QR o límites diarios/por cuenta nueva? ¿Cuántos decimales acepta `amount`?
> 8. Si un `POST` responde 503 o 429, ¿está garantizado que no se procesó?
> 9. ¿Cuántas veces y durante cuánto tiempo reintentan los webhooks?
> 10. ¿`datePaid` de `GET /transaction/{id}` viene en segundos Unix? ¿La respuesta incluye `metadata.externalMetadata`?
> 11. ¿Existe algún webhook o estado para QR expirado?
> 12. ¿Se pueden tener varios webhooks por cuenta, o uno solo para todas las integraciones?
>
> ¡Gracias! 🙌
