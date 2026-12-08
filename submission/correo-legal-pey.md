<!-- ENVIADO el 7 dic 2026 desde el Gmail de Saul a legal@pey.mx (texto exacto). Guarda la respuesta:
según §7 "Zonas grises" es la confirmación por escrito; cítala en la entrega si confirman. -->

**Para:** legal@pey.mx
**Asunto:** Consulta de zona gris (Reglas §7) – Proyecto "Tanda Clara", Hackatón México 2026
**Estado:** enviado 7 dic 2026 · respuesta: _pendiente_

Hola, equipo legal de pey:

Soy Saul Wade, representante del proyecto "Tanda Clara" en el Hackatón México 2026. Conforme a la sección 7 de las Reglas ("Zonas grises"), les pido confirmar por escrito si nuestro modelo es válido antes del cierre de Postulación.

Qué hace: Tanda Clara organiza tandas (ahorro rotativo entre conocidos). Cada integrante registra su propia CLABE como cuenta bancaria bajo la API key del proyecto, con su consentimiento explícito en la app. En cada ronda, la cuota de cada integrante se cobra con un QR o notificación push CoDi usando el bankAccountId de quien recibe esa ronda, así que el dinero liquida directo en la cuenta de esa persona. La app nunca recibe, concentra ni custodia fondos; solo orquesta los cobros y publica un registro de pagos sin teléfonos ni CLABEs. No hay intereses, comisiones ni préstamos.

Preguntas:
1. ¿Es válido este esquema como "dispersión directa a terceros" (permitida en la tabla de la sección 7), considerando que el inciso (c) menciona "generar cobros a favor de cuentas que no sean del titular de las Credenciales"?
2. ¿Confirman que una tanda así, sin intermediación de fondos, no se considera captación de dinero ni financiamiento colectivo?
3. Eliminamos cualquier modo en el que los pagos se concentren en la cuenta del titular para luego repartirse. ¿Hay algún otro ajuste que debamos hacer?

Gracias por su tiempo. Quedo atento.

Saul Wade
Representante del proyecto "Tanda Clara"
Demo: https://d2zs3p9aqz129r.cloudfront.net


---

## Respuesta de Pey (7 dic 2026, 18:07, Ramón Orraca, de legal de Pey)

Resumen fiel (el correo original queda en el Gmail de Saul):

1. **Sí, el esquema es válido.** La dispersión directa, donde el dinero liquida en la cuenta de quien recibe la ronda con su propio `bankAccountId`, cumple con la integración permitida.
2. Al no concentrar fondos, no intermediar recursos ni cobrar intereses o comisiones, **no cae en captación de dinero ni en financiamiento colectivo**.
3. Quitar la concentración de fondos fue el ajuste correcto; **no hacen falta más ajustes** con la arquitectura actual.
