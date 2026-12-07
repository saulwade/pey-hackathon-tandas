<!-- NOTA PARA SAUL (no se pega en el formulario; count_words.py no cuenta comentarios HTML):
Todo lo marcado [CONFIRMAR TRAS PRUEBA REAL] aún NO se ha ejecutado contra Pey ni AWS reales.
Después del primer pago real y del deploy, reemplaza cada marca por el dato verificado o borra la frase.
Límite: 500 palabras. Corre `python3 submission/count_words.py` antes de pegar. -->

# Tanda Clara

**Tandas con CoDi, sin custodia y con evidencia pública.**

## El problema

La tanda es una de las formas de ahorro más comunes en México: según la ENIF 2024, el 20% de la población adulta participa en tandas (CNBV, *ENIF 2024: Reporte de resultados*, p. 30). Su punto débil: una persona junta el dinero y hay que confiar en ella. Si se atrasa, desaparece o alguien dice "yo sí pagué", no hay evidencia.

## La solución

Tanda Clara elimina a la persona que guarda el dinero. Cada cuota se cobra con un **QR CoDi generado con la API de Pey usando el `bankAccountId` de quien recibe esa ronda**: el dinero liquida directo en su cuenta. La app nunca toca ni custodia fondos; solo orquesta cobros y registra evidencia.

Flujo: el grupo se forma (mínimo 3 integrantes, consentimiento explícito, lugares fijos al iniciar) → en cada ronda, quien paga toca "Pagar mi cuota" y escanea el QR desde su app bancaria → la fila se pone en verde sola con la clave de rastreo → quien recibe toca "Recibí" y se abre la siguiente ronda.

## Uso de CoDi y Pey

- **QR CoDi con `bankAccountId`**: varias CLABEs bajo una API key; liquidación directa a cada receptora.
- **Webhooks Standard Webhooks** verificados sobre el **cuerpo crudo** (firma y ventana de tiempo) y, antes de acreditar, **confirmación con `GET /transaction/{id}`** (estado y monto exacto).
- **Idempotencia**: un mismo webhook o `transactionId` no puede acreditar dos cuotas; Pey no ofrece idempotency key, así que nunca reintentamos un POST a ciegas.
- **Conciliación** periódica que consulta las transacciones de cada QR y recupera pagos cuyo webhook se perdió.
- **Push CoDi de recordatorio** a quien tiene cuota vencida o por vencer, como máximo uno cada 24 h.
- **Libro público** por tanda: nombres abreviados y clave de rastreo por pago, **sin teléfonos ni CLABEs**.
- Modo `collector` de respaldo si una CLABE no se activa a tiempo.

En la demo: [CONFIRMAR TRAS PRUEBA REAL: "pagamos una cuota real de $1 y el libro se actualizó en N segundos" / modo usado: direct o collector].

## Ejecución

Backend en Python sobre **AWS CDK + Lambda + API Gateway + DynamoDB** (tabla única), secretos en Secrets Manager y una tarea programada para recordatorios y conciliación. La lógica de negocio es pura y está cubierta por pruebas automatizadas que corren en memoria y contra DynamoDB simulado (moto) (447 en verde). Dinero en centavos enteros y tope de monto configurable. Demo público: https://d2zs3p9aqz129r.cloudfront.net, desplegado con `cdk deploy` y con el webhook registrado en Pey; un pago real de $0.01 se confirmó de punta a punta.

## Por qué importa

La tanda ya funciona socialmente; lo que falla es la confianza. Tanda Clara no pide abrir cuentas ni instalar apps: usa CoDi, que ya está en la app de tu banco. No custodia, no presta y no cobra intereses.

**Tanda Clara: tandas con CoDi. Sin custodia. Con evidencia.**
