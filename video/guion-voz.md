# Guion de voz en off · Tanda Clara (≈ 2:55, ~380 palabras)

Estructura alineada a `docs/14-demo-motion-graphics.md`. Los subtítulos (`subtitulos.srt`) usan **exactamente** este texto y estos tiempos; si cambias una frase o un tiempo aquí, regenera o edita el SRT.

- Ritmo: natural, ~2.3 palabras por segundo. Graba la voz aparte (celular a 20 cm, cuarto silencioso) y ajústala al corte.
- El motion (`video/motion/tanda_motion_preview.mp4`, 48.5 s, render del 6 dic con la cifra ENIF verificada; vuelve a renderizar con `python3 render.py --out tanda_motion_preview.mp4` tras llenar la URL) se usa en dos partes: escenas 1–3 (0:00–0:24.5 del motion) al inicio y escenas 4–6 (0:24.5–0:48.5) al final. En el editor, alarga o congela el último cuadro de cada escena para cubrir los tiempos de abajo.
- Lo marcado `[CONFIRMAR TRAS PRUEBA REAL]` depende de lo que pase en la grabación del jueves: dilo solo si ocurrió así.

| Tiempo | Imagen | Voz |
|---|---|---|
| 0:00–0:06 | Motion escena 1 (monedas que se juntan) | En una tanda, alguien guarda tu dinero. Y tú solo confías. |
| 0:06–0:14 | Motion escena 2 (dato ENIF con fuente en pantalla) | Uno de cada cinco adultos en México participa en tandas, según la Encuesta Nacional de Inclusión Financiera 2024. |
| 0:14–0:30 | Motion escena 3 (B → QR → CoDi + Pey → A) | Tanda Clara quita de en medio a quien guarda el dinero. Cada cuota se paga con un QR CoDi, generado con la API de Pey, que liquida directo en la cuenta de quien le toca recibir. Sin custodia y sin abrir un banco nuevo. |
| 0:30–0:50 | **Grabación**: laptop, libro público de la tanda de ejemplo | Esta es una tanda real de tres integrantes del equipo, con cuota de un peso. Abro la liga y veo el libro público: a quién le toca recibir esta ronda, quién ya pagó y quién falta. Cada integrante registró su cuenta una sola vez al unirse. No hay teléfonos ni CLABEs a la vista. |
| 0:50–1:15 | **Grabación**: "Pagar mi cuota" → QR en pantalla → celular escanea desde la app del banco | Ahora pago mi cuota. Toco "Pagar mi cuota" y la app le pide a Pey un QR CoDi por el monto exacto, dirigido a la cuenta de quien recibe esta ronda. Lo escaneo desde la app de mi banco, reviso el monto y confirmo el pago. Si el monto no coincide, el sistema lo marca para revisión. |
| 1:15–1:50 | **Grabación**: libro en la laptop; la fila cambia a verde con clave de rastreo; ronda "fondeada" | En cuanto el pago se liquida, Pey nos avisa con un webhook firmado. Antes de marcar nada, verificamos la firma y confirmamos la transacción directamente con la API de Pey. Si el mismo aviso llega dos veces, la cuota no se acredita doble. Y listo: la fila se puso en verde sola, con la clave de rastreo del pago. Cuando todos pagan, la ronda queda fondeada. [CONFIRMAR TRAS PRUEBA REAL: si fue en modo collector, agrega: "En esta demo el dinero llega a la cuenta del equipo; la liquidación directa a cada integrante ya está implementada."] |
| 1:50–2:15 | **Grabación**: receptora toca "Recibí"; se abre la ronda 2; celular muestra el push CoDi | Quien recibe revisa su cuenta y toca "Recibí". La ronda se cierra y se abre la siguiente. Y si alguien se atrasa, le llega un recordatorio por notificación push de CoDi, como máximo una vez al día. Así cada ronda deja evidencia de quién pagó y quién recibió. Nadie tuvo que juntar el dinero. |
| 2:15–2:27 | Motion escena 4 (libro público) | Todo queda en un libro público que nadie puede maquillar: nombres abreviados y una clave de rastreo por cada pago. |
| 2:27–2:42 | Motion escena 5 (insignias de robustez) | Y está hecho para no fallar: webhooks verificados, confirmación con la API, procesamiento idempotente, conciliación automática si un aviso se pierde, y todo desplegado en AWS con CDK, Lambda y DynamoDB. |
| 2:42–2:55 | Motion escena 6 (cierre con URL) | Tanda Clara: tandas con CoDi. Sin custodia. Con evidencia. Pruébala en la liga que ves en pantalla. Soy Saul, del equipo Tanda Clara. Gracias. |
| 2:55–3:00 | Cuadro final congelado (URL) | (silencio) |

Conteo de la voz: 379 palabras sin la nota de modo collector (≈ 2.3 palabras por segundo en 2:45 de voz). El SRT tiene 44 subtítulos, líneas ≤ 42 caracteres, ≤ 2 líneas, máx. ~14 caracteres por segundo.

## Notas de dicción
- "CoDi" se pronuncia "co-di". "Pey" como "pei".
- Pausa breve (medio segundo) después de "confirmo el pago" mientras llega el webhook; no rellenes con voz si la pantalla tarda: corta el tiempo muerto en edición y dilo con honestidad si se aceleró ("acelerado 2x" en pantalla).
- Si el push no llegó en ningún banco, cambia la última frase de 1:50–2:15 por: "Los recordatorios se envían por push de CoDi; algunos bancos no los muestran." y quita el cuadro del celular.
