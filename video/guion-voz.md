# Guion de voz en off · Tanda Clara (2:56 + 4 s de cuadro final = 3:00)

Los subtítulos (`subtitulos.srt`) usan **exactamente** este texto y estos tiempos; si cambias una frase o un tiempo aquí, edita el SRT.

- **Modo único: directo.** Cada cuota liquida en la CLABE de quien recibe esa ronda; Tanda Clara nunca recibe ni guarda dinero. No hay plan B con cuenta del equipo: si algo falla en la grabación, se repite la toma.
- El video debe mostrar el **flujo completo de un cobro CoDi**: se genera (push y QR) → se paga en la app bancaria → webhook → la fila se pone verde sola → "Recibí".
- Ritmo: natural, ~2.4 palabras por segundo. Graba la voz aparte (celular a 20 cm, cuarto silencioso) y ajústala al corte.
- Motion (`video/motion/tanda_motion_preview.mp4`, 48.5 s; no hace falta re-renderizar): escenas 1–3 (0:00–0:24.5 del motion) al inicio y escenas 4–6 (0:24.5–0:48.5) antes de los bounties. Alarga o congela el último cuadro de cada escena para cubrir los tiempos de abajo.
- Lo marcado `[CONFIRMAR TRAS PRUEBA DEL JUEVES]` depende de la tanda real con 3 celulares: dilo solo si ocurrió así.

| Tiempo | Imagen | Voz |
|---|---|---|
| 0:00–0:06 | Motion escena 1 (monedas que se juntan) | En una tanda, alguien guarda tu dinero. Y tú solo confías. |
| 0:06–0:14 | Motion escena 2 (dato ENIF con fuente en pantalla) | Uno de cada cinco adultos en México participa en tandas, según la Encuesta Nacional de Inclusión Financiera 2024. |
| 0:14–0:26 | Motion escena 3 (B → QR → CoDi + Pey → A) | Tanda Clara quita de en medio a quien guarda el dinero. Cada cuota viaja por CoDi, con la API de Pey, directo a la cuenta de quien le toca recibir. |
| 0:26–0:42 | **T1** Cel 1 (Saul): crear tanda → compartir liga por WhatsApp | Esta es una tanda real, con tres celulares y cuota de un peso. Creo la tanda: cuota, frecuencia y lugares. Y comparto la liga por WhatsApp. |
| 0:42–0:56 | **T2** Cel 2 (Ana): abrir liga → unirse (nombre, celular, CLABE, casilla de consentimiento) → Cel 1: "Iniciar" | Ana abre la liga y se une con su nombre, su celular y su CLABE, una sola vez, aceptando las reglas. Con los tres lugares llenos, inicio la tanda. |
| 0:56–1:14 | **T3** Cel 2 (Ana): "Pagar desde este cel" → llega el cobro CoDi push a su app bancaria → revisa monto → acepta | En la ronda uno recibo yo. Ana toca "Pagar desde este cel" y Tanda Clara le pide a Pey un cobro CoDi push a mi cuenta. Le llega a su app bancaria, revisa el monto y acepta. Sin escanear nada. |
| 1:14–1:30 | **T4** Cel 3 (Beto): "Pagar mi cuota" → QR en pantalla → lo escanea con la app del banco en otro teléfono → confirma | Beto prefiere el QR. Toca "Pagar mi cuota", aparece un QR CoDi por el monto exacto y lo escanea con la app de su banco desde otro teléfono. |
| 1:30–1:56 | **T5** Cel 1 (libro): las filas de Ana y Beto se ponen verdes solas con clave de rastreo; ronda "fondeada". Inserto opcional: comprobante del banco con la misma clave | En cuanto el pago se liquida, Pey nos avisa con un webhook firmado. Verificamos la firma y confirmamos con la API de Pey que la transacción está pagada, por el monto exacto y amarrada a ese cobro. Si el aviso llega dos veces, no se acredita doble. Y la fila se pone verde sola, con su clave de rastreo. [CONFIRMAR TRAS PRUEBA DEL JUEVES: si tardó, pon "acelerado" en pantalla] |
| 1:56–2:14 | **T6** Cel 1: app del banco (saldo tapado) → "Recibí" → se abre la ronda 2 → botón "¿Quién falta?" abre WhatsApp | Reviso mi banco: el dinero llegó directo a mi cuenta. Toco "Recibí", la ronda se cierra y se abre la siguiente. Y si alguien se atrasa, "¿quién falta?" arma el recordatorio por WhatsApp. |
| 2:14–2:26 | Motion escenas 4–5 (libro público, insignias de robustez) | Todo queda en un libro público, sin teléfonos ni CLABEs. Desplegado en AWS con CDK, y con cuatrocientas cuarenta y siete pruebas en verde. |
| 2:26–2:36 | Motion escena 6 (cierre con URL) | Tanda Clara: tandas con CoDi. Sin custodia. Con evidencia. Pruébala en la liga en pantalla. |
| 2:36–2:56 | **T7** Bounties: WooCommerce (página de pago del pedido con QR → pedido pagado) y Shopify (página de gracias con QR → pedido pagado en el admin) | Y el mismo motor cobra en tiendas. Nuestro plugin de WooCommerce para WordPress muestra el QR CoDi al pagar el pedido. En Shopify, la app pone el QR en la página de gracias y marca el pedido como pagado. Soy Saul, del equipo Tanda Clara. Gracias. |
| 2:56–3:00 | Cuadro final congelado (URL del demo) | (silencio) |

Conteo de la voz: 359 palabras en 2:56 (≈ 2.1 palabras por segundo, deja aire para las pausas). El SRT tiene 45 subtítulos, líneas ≤ 42 caracteres, ≤ 2 líneas y máx. ~14 caracteres por segundo.

## Notas de dicción
- "CoDi" se pronuncia "co-di". "Pey" como "pei".
- Pausa breve después de "y acepta" y de "otro teléfono" mientras llega el webhook; no rellenes con voz si la pantalla tarda: corta el tiempo muerto en edición y, si aceleraste, pon "acelerado" en pantalla.
- Si el push no llegó en ningún banco el jueves, repite la toma con otro banco antes de cambiar el guion; solo si no hay forma, cambia T3 por: "Ana toca 'Pagar desde este cel'; en su banco el push no aparece, así que paga con el QR." y avisa al líder.
- Exporta y comprueba la duración: debe quedar en **3:00 o menos**.
