# 14 · Demo con motion graphics — ¿se puede? Sí, con estas condiciones

**Veredicto:** sí. Construir lun 7 → jue 10 (4 días), **vie 11 = día de demo/video**, sáb 12 = revisar y enviar antes de las 18:00. El motion graphics ya está montado (`video/motion/`): lo renderizas en ~1 min; lo que NO se puede dejar para el viernes es la **grabación del cobro real**.

## Condiciones para que funcione
1. **Jueves 10 a medianoche: código congelado** y flujo real probado (un pago real de $1 con webhook).
2. **Graba las capturas de pantalla reales el jueves en la noche** (o viernes temprano): el cobro CoDi en vivo es lo que más pesa en el criterio CoDi/Pey (30%). El motion graphics explica; la grabación **prueba**.
3. Si las CLABEs de los integrantes no se activan: usa la CLABE de prueba de Pey (`012180015826225713`) o la de un integrante ya `ACTIVE`. **Nunca** concentres pagos en una cuenta del equipo (Reglas §7).
4. Reserva el sábado solo para exportar, subir y llenar el formulario. No grabes nada nuevo el sábado.

## Kit de motion incluido (`video/motion/`)
- `scenes.html`: 6 escenas animadas (problema → dato → flujo directo CoDi → libro público → robustez → cierre), 46 s, 1920×1080. **Todos los textos están en `CFG` arriba del archivo**; ahí cambias nombres, dato ENIF (⚠️ verifica la cifra) y tu URL.
- `render.py`: renderiza determinista a MP4 (Playwright + ffmpeg): `pip install playwright && playwright install chromium && python3 render.py`.
- `tanda_motion_preview.mp4`: ejemplo ya renderizado (con textos de muestra y "[tu URL del demo]").
- Cómo usarlo en el video final: edítalo en CapCut/DaVinci/iMovie como **intro (0:00–0:45)** y **cierre**, y pon tu **grabación real de pantalla** en medio.

## Estructura del video final (≤ 3:00) — usa estos tiempos
| Tiempo | Qué se ve | Fuente |
|---|---|---|
| 0:00–0:12 | Problema: "alguien guarda tu dinero" + dato | Motion (escenas 1–2) |
| 0:12–0:30 | Cómo funciona: cuota directa por CoDi a quien le toca | Motion (escena 3) |
| 0:30–1:50 | **Cobro real**: abrir link → "Pagar mi cuota" → QR → pagar desde app bancaria → fila en verde con clave de rastreo → "fondeada" | **Grabación de pantalla + celular** |
| 1:50–2:15 | Receptora toca "Recibí"; push CoDi de recordatorio | Grabación |
| 2:15–2:40 | Libro público + robustez (webhook firmado, idempotente, conciliación) | Motion (escenas 4–5) |
| 2:40–3:00 | Cierre y URL | Motion (escena 6) |
Si el motion queda corto, acelera o recorta escenas en `SC`/`DUR`.

## Checklist de grabación
- Celular y laptop con 100% de batería; modo No molestar; notificaciones privadas ocultas.
- Pantalla del banco: **tapa saldo y datos personales** (edita o recorta).
- Monto real pequeño ($1) y cuentas del equipo. Graba 3 tomas del pago; elige la mejor.
- Audio: voz en off grabada aparte (celular a 20 cm, cuarto silencioso), español claro; guion en `docs/07`.
- Subtítulos en español (muchos jueces ven sin sonido).
- Exporta 1080p MP4 (H.264), sube a YouTube **no listado** y verifica que abra en ventana privada.
- Plan B: video pregrabado completo por si el webhook falla en vivo (siempre entrega el grabado).

## Herramientas sugeridas
Grabación: OBS (pantalla) + el propio celular (QuickTime/AirPlay o grabación nativa). Edición: CapCut o DaVinci Resolve. Voz: Audacity. Todas gratuitas.
