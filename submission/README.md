# Entrega · Tanda Clara (Hackatón México 2026 de Pey)

Cierre: **sáb 12 dic 2026, 23:59 CDMX**. Meta: enviar a las **18:00**.

| Entregable | Archivo | Límite |
|---|---|---|
| Descripción | `descripcion.md` | ≤ 500 palabras |
| Instrucciones de prueba | `instrucciones-prueba.md` | ≤ 1000 palabras |
| Componentes previos | `componentes-previos.md` | — |
| Integrantes | `integrantes.md` | — |
| Video ≤ 3 min | `../video/` (guion, subtítulos, lista de tomas, motion) | ≤ 3:00 |
| Demo público | https://d2zs3p9aqz129r.cloudfront.net | — |

## Conteo de palabras

`python3 submission/count_words.py` (solo stdlib; sale con código 1 si algo excede).
Cuenta títulos, viñetas, tablas y placeholders; **no** cuenta comentarios `<!-- -->` (notas internas) ni bloques de código (se reportan aparte en la columna "código").

Resultado al 6 dic 2026 (con placeholders todavía):

```
archivo                      palabras  código  límite  estado
descripcion.md                    472       0     500  OK
instrucciones-prueba.md           743      18    1000  OK
componentes-previos.md            311       0       -  OK
integrantes.md                     65       0       -  OK
```

La descripción tiene 28 palabras de margen: al reemplazar placeholders, vuelve a correr el script.

## Dato de impacto (verificado en fuente oficial el 6 dic 2026)

- **20 % de la población adulta participa en tandas** (2024; 18 % en 2021). Población adulta de 70 años y menos.
- Fuente: CNBV (2025), *Encuesta Nacional de Inclusión Financiera (ENIF) 2024: Reporte de resultados*, p. 30 (numeración impresa; p. 34 del PDF), gráfica "Tenencia de ahorro informal por tipo". https://www.cnbv.gob.mx/Inclusi%C3%B3n/Anexos%20Inclusin%20Financiera/Reporte_ENIF2024.pdf
- Mismo reporte, p. 30: guardar dinero en casa (41 %) es la forma de ahorro informal más común; tandas (20 %) la segunda.
- Contexto INEGI (ENIF 2024, *Principales resultados*, lámina "Formas de ahorro"): 36.6 % solo ahorro informal y 21.6 % ambos tipos en 2024. https://www.inegi.org.mx/contenidos/programas/enif/2024/doc/enif_2024_resultados.pdf
- Ojo: `docs/04-datos-mercado.md` decía "1 de cada 5 adultos **con ahorro informal**"; la fuente dice 20 % **de la población adulta** (no solo de quienes ahorran informalmente). Ya está corregido en el video y en la descripción.

## Checklist de envío

**Jueves 10 (noche)**
- [ ] Código congelado; `cd code/backend && pytest -q` en verde; anota el número de pruebas.
- [ ] Desplegado (`cdk deploy`), webhook registrado en Pey, demo público con HTTPS.
- [ ] Pago real de $1 de punta a punta (QR → webhook → verde → "Recibí").
- [ ] Grabación según `../video/lista-de-tomas.md` (checklist de privacidad incluido).

**Viernes 11**
- [ ] Llenar `https://d2zs3p9aqz129r.cloudfront.net` e `[INTEGRANTES]` en `video/motion/scenes.html` (objeto `CFG`) y re-renderizar: `cd video/motion && python3 render.py --out tanda_motion_preview.mp4`.
- [ ] Grabar voz con `../video/guion-voz.md`; ajustar `../video/subtitulos.srt` si cambian tiempos o frases.
- [ ] Editar y exportar 1080p H.264 ≤ 3:00; subir a YouTube **no listado**; abrir en ventana privada.
- [ ] Reemplazar todos los `[CONFIRMAR ...]` y `[PLACEHOLDERS]` en `submission/`: `grep -rn "\[" submission/*.md`.
- [ ] `python3 submission/count_words.py` → todo OK.

**Sábado 12 (solo enviar)**
- [ ] Abrir el demo en celular con datos móviles (no wifi de casa) y en ventana privada.
- [ ] Repo sin secretos: `git grep -n "whsec_\|PEY_API_KEY=\|APP_SECRET="` sin valores reales.
- [ ] Pegar descripción (sin el comentario HTML), instrucciones, componentes previos e integrantes en el formulario.
- [ ] Liga del video y del demo probadas desde otro dispositivo.
- [ ] Enviar antes de las 18:00 y guardar captura de la confirmación.
