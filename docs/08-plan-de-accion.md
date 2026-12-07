# 08 · Plan de acción (6 días: dom 6 dic → sáb 12 dic 23:59)

## 🚨 Riesgo crítico: activación de CLABE
Pey tarda **hasta 5 días hábiles**. Si registras el lunes 7 → peor caso viernes 11 (justo). **Registra HOY/lunes a primera hora**. Plan B: la CLABE de prueba `012180015826225713` para la demo. *(Actualizado 7 dic: el modo `collector` se eliminó por las Reglas §7; las menciones de abajo son históricas.)*

**Versión 4 + 1 + 1:** construir lun 7 → jue 10; **vie 11 = demo/video con motion graphics** (ver doc 14); sáb 12 = revisar y enviar antes de las 18:00.

| Día | Meta | Entregable |
|---|---|---|
| **Dom 6 (hoy)** | API key de Pey; **registrar CLABEs del equipo (mín. 3)**; `pytest`; leer docs 01–03; mandar preguntas a Pey/organizador (doc 13) | CLABEs en `PENDING` |
| **Lun 7** | `cdk deploy`; secretos; webhook en Pey; `smoke_pey.py` con $0.01; corregir cliente según respuesta real | Pago real recibido por webhook |
| **Mar 8** | Flujo completo en modo collector contra Pey real; front-end móvil; libro público | Ronda completa de punta a punta |
| **Mié 9** | Modo `direct` si hay CLABEs ACTIVE; conciliación y recordatorios; **bounty WordPress** (medio día, ver doc 09) | Demo con liquidación directa (o collector) |
| **Jue 10** | Pulido, bugs, datos de ejemplo; **congelar código**; probar con pago real de $1; **grabar capturas reales por la noche** | Capturas y tanda de ejemplo listas |
| **Vie 11** | Montaje: motion (`video/motion`) + grabación + voz + subtítulos; escribir descripción (≤500 palabras), instrucciones (≤1000), declaración de componentes previos | Video final y textos |
| **Sáb 12** | Revisar con ojos frescos; subir; **enviar antes de las 18:00**; no tocar código | **Entrega** |

## Registro de riesgos
| Riesgo | Prob. | Impacto | Mitigación |
|---|---|---|---|
| CLABEs no activas a tiempo | Media | Alto | Registrar ya; modo collector; CLABE de prueba |
| Rutas/payload de Pey distintos al supuesto | Media | Medio | `smoke_pey.py` el lunes; arreglar `pey_client.py` |
| Webhook no llega | Baja | Alto | `reconcile_round` + video pregrabado |
| Registro de CLABEs de terceros no permitido | Media | Alto | Preguntar a Pey el lunes; si no se puede → modo collector |
| Bug en producción AWS (IAM, timeouts) | Media | Medio | Desplegar el lunes, no el viernes |
| Se cae el demo el día del juicio | Baja | Alto | Mantener tanda de ejemplo + video |

## Reglas del equipo
Congelar funcionalidades el **jueves noche**. Un solo dueño para: infra, front, video/pitch. Commits pequeños.
