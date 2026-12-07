# 05 · Producto: Tanda Clara

**Una línea:** tandas entre amigos donde cada cuota se paga con CoDi **directo a quien le toca**, y todos ven un libro público de quién pagó, sin que nadie custodie el dinero.

## Problema
En una tanda tradicional una persona (el/la "tandero/a") junta el dinero y lo entrega. Riesgos: desaparece, atrasa pagos, hay disputas ("yo sí pagué"), lugares revendidos.

## Solución
- Grupo cerrado de N integrantes (3–30), cuota fija, frecuencia semanal/quincenal/mensual.
- Orden de cobro = **slot** (público, fijo desde el inicio; los lugares se bloquean al iniciar).
- Cada ronda: los demás pagan su cuota con un **QR CoDi** cuyo destino es la **CLABE registrada de quien recibe** (`bankAccountId`).
- **Webhook firmado** → la cuota se marca pagada (confirmada además con `GET /transaction`).
- **Libro público**: nombres abreviados, sin teléfonos ni CLABEs, con clave de rastreo por pago.
- Quien recibe confirma **"recibí"** → cierra ronda y abre la siguiente (o reporta problema → `disputed`).
- **Recordatorios** push CoDi (1 cada 24 h) cuando vence o está por vencer.
- **Puntaje de confianza** = pagos a tiempo / pagos hechos.
- **Conciliación** cada hora/por demanda recupera pagos cuyo webhook se perdió.

## Modos
| Modo | Qué hace | Cuándo usarlo |
|---|---|---|
| `direct` | Cada integrante registra su CLABE; cuota va a la CLABE del receptor | Producto real; requiere CLABEs `ACTIVE` (hasta 5 días hábiles) |
| ~~`collector`~~ | **Eliminado el 7 dic** (Reglas §7 prohíben concentrar pagos de terceros). La API responde 400 `mode_not_allowed` | Nunca |

## Reglas de negocio implementadas
Mín. 3 integrantes · consentimiento obligatorio · lugares bloqueados al iniciar · pago por monto exacto (si difiere → `mismatch`) · un `transactionId` solo puede acreditar una cuota · solo el receptor confirma/disputa · QR expira en 1 h.

## Lo que NO hace (decirlo en el pitch, es una fortaleza)
No custodia dinero, no presta, no cobra intereses, no es un banco. La app orquesta cobros CoDi y registra evidencia.

## Preguntas legales abiertas
Ver `10-legal-riesgos.md` (no es asesoría legal): ¿Pey permite registrar CLABEs de terceros bajo una misma API key y con qué KYC? Pregunta al equipo de Pey en el hackatón.
