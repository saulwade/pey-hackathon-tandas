# 02 · Mapa de competencia: qué van a construir los demás (y por qué tú no)

Un hackatón de cobros CoDi atrae ideas obvias. Mapa de saturación (inferido de la naturaleza del reto y de productos existentes; **no** es una lista de equipos inscritos):

| Idea | Saturación esperada | Por qué |
|---|---|---|
| Dividir cuenta del restaurante | 🔴 muy alta | Es el "hello world" de pagos P2P |
| Colecta / regalo grupal | 🔴 muy alta | Coperacha ya existe |
| Punto de venta / QR para negocio | 🔴 muy alta | Caso más directo de CoDi |
| Cuotas de gimnasio / escuela / condominio | 🟠 alta | Cobros recurrentes obvios |
| Fiado digital para tienditas | 🟠 alta | Tema popular |
| Links de pago para redes sociales | 🟠 alta | Pey ya tiene payment links |
| **Tanda digital con trazabilidad** | 🟢 baja | Requiere entender multi-CLABE por API key, webhooks, reglas sociales |

## Por qué la tanda es un buen hueco
- Es un hábito **masivo y cultural** en México (ver `04-datos-mercado.md`), pero casi nadie en el hackatón lo trabajará con rigor: el problema difícil no es la UI, es **a quién llega el dinero y quién lo prueba**.
- **Ya existen** apps de tandas / ahorro en grupo (⚠️ verifica competidores locales antes del pitch: busca "tanda app México"). Tu diferencia: **no custodia dinero** y **cada cuota va por CoDi directo a la CLABE de quien le toca**, con **libro público** verificable.
- Internacionales de referencia (no son lo mismo, sirven como analogía): KakaoBank "cuenta de grupo", Spond (cuotas de clubes), Tikkie (pedir dinero entre amigos).

## Riesgo: que alguien más haga tandas
Mitiga con: (1) ejecución muy superior (tests, webhooks firmados, conciliación), (2) uso profundo de la API (multi-CLABE, push, reconciliación), (3) video con un cobro real, (4) narrativa de **confianza** (fraudes de tandas reales), no solo "app de tandas".
