// Genera submission/deck/tanda-clara.pptx (mismo contenido que src.html).
// Uso:  NODE_PATH="$(npm root -g)" node submission/deck/build_pptx.js
// Requiere pptxgenjs (npm i -g pptxgenjs). Coordenadas pensadas en un lienzo de 1600x900 px
// (como la versión web) y convertidas a pulgadas: 160 px = 1 in.
const path = require("path");
const pptxgen = require("pptxgenjs");

const HERE = __dirname;
const P = (px) => px / 160;          // px -> pulgadas
const T = (px) => Math.round(px * 0.45 * 10) / 10; // px -> pt (1600 px = 10 in = 720 pt)

const C = {
  berry: "B0174F", berryD: "7E0F38", berrySoft: "FBE3EC", berryMid: "C8386C", pinkTxt: "F7CADB",
  cream: "FBF6EE", paper: "FFFFFF", ink: "1E1B18", muted: "6B625A", line: "E7DCCB", sand: "F3EADC",
  jade: "0B7257", jadeSoft: "DBF2E8", gold: "E9B949", dark2: "2C2723", dark3: "433B35", darkTxt: "CFC4B8",
  wp: "21759B", sh: "3E7A2E",
};
const HEAD = "Arial Rounded MT Bold";
const BODY = "Arial";
const MONO = "Menlo";

const pres = new pptxgen();
pres.layout = "LAYOUT_16x9";
pres.author = "Equipo Tanda Clara";
pres.title = "Tanda Clara · Pitch · Hackatón México 2026 (Pey / CoDi)";

// ---------- helpers ----------
function text(s, str, x, y, w, h, o = {}) {
  s.addText(str, Object.assign({
    x: P(x), y: P(y), w: P(w), h: P(h), margin: 0, fontFace: BODY, fontSize: T(22),
    color: C.ink, valign: "top",
  }, o));
}
function rrect(s, x, y, w, h, fill, o = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, Object.assign({
    x: P(x), y: P(y), w: P(w), h: P(h), rectRadius: o.r !== undefined ? o.r : 0.14,
    fill: { color: fill }, line: o.line ? { color: o.line, width: o.lw || 1.25 } : { type: "none" },
  }, o.dash ? { line: { color: o.line, width: 1.5, dashType: "dash" } } : {}));
}
function circle(s, cx, cy, r, fill, label, o = {}) {
  s.addShape(pres.shapes.OVAL, { x: P(cx - r), y: P(cy - r), w: P(2 * r), h: P(2 * r), fill: { color: fill }, line: { type: "none" } });
  if (label !== undefined) {
    text(s, label, cx - r, cy - r, 2 * r, 2 * r, { align: "center", valign: "middle", fontFace: HEAD, bold: true, fontSize: T(o.fs || 28), color: o.color || "FFFFFF" });
  }
}
function scallopTop(s) {
  s.addShape(pres.shapes.RECTANGLE, { x: 0, y: 0, w: 10, h: P(16), fill: { color: C.berry }, line: { type: "none" } });
  for (let x = 0; x < 1600; x += 28) {
    s.addShape(pres.shapes.OVAL, { x: P(x + 1), y: P(16 - 13), w: P(26), h: P(26), fill: { color: C.berry }, line: { type: "none" } });
  }
  // tapa la mitad superior que sobresale: no hace falta, queda dentro de la banda
}
function kicker(s, str, color) {
  text(s, str.toUpperCase(), 96, 100, 1200, 28, { fontSize: T(20), bold: true, color: color || C.berry, charSpacing: 1.5 });
}
function title(s, str, y = 132, h = 150, color) {
  text(s, str, 96, y, 1408, h, { fontFace: HEAD, fontSize: T(60), bold: true, color: color || C.ink, valign: "top", paraSpaceAfter: 0 });
}
function foot(s, left, n, dark) {
  text(s, [
    { text: "Tanda Clara", options: { bold: true, color: dark ? C.gold : C.berry } },
    { text: " · " + left, options: { color: dark ? "9C9086" : C.muted } },
  ], 96, 836, 1100, 24, { fontSize: T(16) });
  text(s, `${n} / 8`, 1300, 836, 204, 24, { fontSize: T(16), align: "right", color: dark ? "9C9086" : C.muted, bold: true });
}
const TAG = "Tandas con CoDi. Sin custodia. Con evidencia.";

// ---------- 1 portada ----------
{
  const s = pres.addSlide();
  s.background = { color: C.berry };
  // logo
  circle(s, 120, 110, 6, "FFFFFF");
  circle(s, 104, 132, 5, C.pinkTxt);
  circle(s, 136, 132, 5, C.pinkTxt);
  text(s, "Hackatón México 2026 · Pey / CoDi", 160, 96, 900, 34, { fontFace: HEAD, bold: true, fontSize: T(30), color: "FFFFFF" });
  text(s, "Tanda\nClara", 96, 200, 900, 270, { fontFace: HEAD, bold: true, fontSize: T(132), color: "FFFFFF", lineSpacingMultiple: 0.85 });
  text(s, [
    { text: "Tandas con CoDi.", options: { breakLine: true } },
    { text: "Sin custodia. ", options: { color: C.gold } },
    { text: "Con evidencia." },
  ], 96, 490, 900, 120, { fontFace: HEAD, bold: true, fontSize: T(46), color: "FFFFFF" });
  text(s, [
    { text: "Demo pública", options: { bold: true, color: "FFFFFF", breakLine: true } },
    { text: "d2zs3p9aqz129r.cloudfront.net", options: { color: C.pinkTxt, hyperlink: { url: "https://d2zs3p9aqz129r.cloudfront.net" } } },
  ], 96, 636, 900, 70, { fontSize: T(24) });
  // anillo de rondas
  const cx = 1180, cy = 430, R = 210;
  s.addShape(pres.shapes.OVAL, { x: P(cx - R), y: P(cy - R), w: P(2 * R), h: P(2 * R), fill: { type: "none" }, line: { color: C.berryMid, width: T(34) } });
  s.addShape(pres.shapes.BLOCK_ARC, { x: P(cx - R - 17), y: P(cy - R - 17), w: P(2 * R + 34), h: P(2 * R + 34), fill: { color: C.gold }, line: { type: "none" }, angleRange: [270, 30], arcThicknessRatio: 0.15 });
  const pts = [[cx, cy - R, "1"], [cx + R * Math.cos(Math.PI / 6), cy + R * Math.sin(Math.PI / 6), "2"], [cx - R * Math.cos(Math.PI / 6), cy + R * Math.sin(Math.PI / 6), "3"]];
  for (const [x, y, l] of pts) circle(s, x, y, 50, "FFFFFF", l, { color: C.berry, fs: 44 });
  text(s, "directo", cx - 200, cy - 50, 400, 70, { fontFace: HEAD, bold: true, fontSize: T(64), color: "FFFFFF", align: "center" });
  text(s, "a quien le toca recibir", cx - 200, cy + 24, 400, 40, { fontSize: T(28), bold: true, color: C.pinkTxt, align: "center" });
  // borde festoneado inferior
  s.addShape(pres.shapes.RECTANGLE, { x: 0, y: P(886), w: 10, h: P(14), fill: { color: C.cream }, line: { type: "none" } });
  for (let x = 0; x < 1600; x += 28) s.addShape(pres.shapes.OVAL, { x: P(x + 1), y: P(886 - 13), w: P(26), h: P(26), fill: { color: C.cream }, line: { type: "none" } });
  s.addNotes("Tanda Clara: tandas con CoDi, sin custodia y con evidencia. Cada cuota liquida directo en la CLABE de quien recibe esa ronda.");
}

// ---------- 2 problema ----------
{
  const s = pres.addSlide();
  s.background = { color: C.cream };
  scallopTop(s);
  kicker(s, "El problema");
  title(s, "La tanda funciona.\nLo que falla es la confianza.");
  rrect(s, 96, 300, 576, 454, C.berry, { r: 0.18 });
  text(s, "20%", 140, 330, 520, 190, { fontFace: HEAD, bold: true, fontSize: T(180), color: "FFFFFF" });
  text(s, "de la población adulta en México participa en tandas.", 140, 528, 500, 80, { fontFace: HEAD, bold: true, fontSize: T(30), color: "FFFFFF" });
  text(s, [
    { text: "Es la 2.ª forma de ahorro informal, después de guardar en casa (41%).", options: { breakLine: true } },
    { text: "Fuente: CNBV, " }, { text: "ENIF 2024: Reporte de resultados", options: { italic: true } }, { text: ", p. 30." },
  ], 140, 624, 500, 90, { fontSize: T(17), color: C.pinkTxt });
  const rows = [
    ["1", "Una persona junta todo el dinero", "El grupo depende de que quien organiza guarde y entregue cada ronda."],
    ["2", "Si se atrasa o desaparece, se pierde", "No hay a quién reclamar: el dinero ya pasó por sus manos."],
    ["3", "\"Yo sí pagué\" sin evidencia", "Capturas de pantalla y listas en chats: nadie puede comprobar quién pagó."],
  ];
  rows.forEach(([n, h, p], i) => {
    const y = 300 + i * 158;
    rrect(s, 752, y, 752, 138, C.paper, { line: C.line, r: 0.12 });
    circle(s, 806, y + 52, 29, C.berrySoft, n, { color: C.berry, fs: 26 });
    text(s, h, 860, y + 26, 620, 40, { fontFace: HEAD, bold: true, fontSize: T(29) });
    text(s, p, 860, y + 70, 620, 60, { fontSize: T(20), color: C.muted });
  });
  foot(s, TAG, 2);
  s.addNotes("Dato verificado: ENIF 2024 (CNBV), p. 30: 20% de la población adulta participa en tandas.");
}

// ---------- 3 solución ----------
{
  const s = pres.addSlide();
  s.background = { color: C.cream };
  scallopTop(s);
  kicker(s, "La solución");
  title(s, "Quitamos de en medio a quien guarda el dinero.", 132, 80);
  text(s, "Cada cuota viaja por CoDi de banco a banco, directo a la CLABE de quien recibe esa ronda. La app solo orquesta los cobros y registra la evidencia.", 96, 218, 1000, 80, { fontSize: T(25), color: C.muted });
  const steps = [
    ["1", "Crear la tanda", "Cuota, frecuencia y número de lugares. Se comparte una liga por WhatsApp.", "Sin instalar nada", false],
    ["2", "Unirse", "Nombre, celular y CLABE una sola vez, con consentimiento explícito. Lugares fijos al iniciar.", "Mínimo 3 integrantes", false],
    ["3", "Pagar la cuota", "\"Pagar desde este cel\" manda un cobro CoDi (push) a tu app bancaria, o escaneas el QR desde otro teléfono.", "Push o QR CoDi", false],
    ["4", "Se pone verde sola", "El webhook de Pey marca la cuota con su clave de rastreo. Quien recibe toca \"Recibí\" y abre la siguiente ronda.", "Evidencia en el libro", true],
  ];
  steps.forEach(([n, h, p, pill, go], i) => {
    const x = 96 + i * 352, y = 330;
    rrect(s, x, y, 320, 420, C.paper, { line: C.line, r: 0.16 });
    circle(s, x + 64, y + 68, 34, go ? C.jade : C.berry, n, { fs: 34 });
    text(s, h, x + 30, y + 128, 270, 44, { fontFace: HEAD, bold: true, fontSize: T(29) });
    text(s, p, x + 30, y + 180, 270, 150, { fontSize: T(19), color: C.muted });
    rrect(s, x + 30, y + 350, 250, 40, go ? C.jadeSoft : C.berrySoft, { r: 0.08 });
    text(s, pill, x + 30, y + 350, 250, 40, { fontSize: T(17), bold: true, color: go ? C.jade : C.berryD, align: "center", valign: "middle" });
    if (i < 3) text(s, "›", x + 318, y + 40, 36, 60, { fontFace: HEAD, fontSize: T(56), bold: true, color: C.berry, align: "center" });
  });
  foot(s, "Recordatorio y \"¿quién falta?\" por WhatsApp", 3);
}

// ---------- 4 CoDi + Pey ----------
{
  const s = pres.addSlide();
  s.background = { color: C.ink };
  kicker(s, "Cómo usamos CoDi y la API de Pey", C.gold);
  text(s, "Del cobro al verde, sin que nadie toque el dinero.", 96, 128, 1408, 80, { fontFace: HEAD, bold: true, fontSize: T(58), color: "FFFFFF" });
  text(s, "COBRAR", 96, 222, 600, 24, { fontSize: T(18), bold: true, color: C.darkTxt, charSpacing: 1.5 });
  text(s, "CONFIRMAR Y CONCILIAR", 830, 222, 600, 24, { fontSize: T(18), bold: true, color: C.darkTxt, charSpacing: 1.5 });
  const L = [
    ["QR", "QR CoDi con bankAccountId", "Una Cuenta Destino por integrante bajo la API key; cada QR liquida en la CLABE de quien recibe esa ronda.", C.berry],
    ["PUSH", "Cobro CoDi push: \"Pagar desde este cel\"", "Llega a la app bancaria de quien paga: no hay que escanear con el mismo teléfono. También sirve de recordatorio.", C.berry],
    ["$", "Monto exacto, en centavos enteros", "Pey no tiene idempotency key: nunca reintentamos un POST a ciegas.", C.berry],
  ];
  const R = [
    ["1", "Webhook firmado (Standard Webhooks)", "Firma y ventana de tiempo verificadas sobre el cuerpo crudo.", C.jade],
    ["2", "GET /transaction/{id} + payableId", "Antes de acreditar: estado PAID, monto exacto y que el pago sea de ese QR.", C.jade],
    ["3", "Idempotencia y conciliación", "Un aviso repetido no acredita doble; una tarea programada recupera pagos cuyo webhook se perdió.", C.jade],
  ];
  [[L, 96], [R, 830]].forEach(([items, x]) => items.forEach(([b, h, d, col], i) => {
    const y = 258 + i * 124;
    rrect(s, x, y, 674, 110, C.dark2, { line: C.dark3, r: 0.12 });
    rrect(s, x + 20, y + 20, b.length > 2 ? 64 : 46, 46, col, { r: 0.07 });
    text(s, b, x + 20, y + 20, b.length > 2 ? 64 : 46, 46, { fontFace: MONO, bold: true, fontSize: T(17), color: "FFFFFF", align: "center", valign: "middle" });
    const tx = x + (b.length > 2 ? 102 : 84);
    text(s, h, tx, y + 18, 674 - (tx - x) - 20, 34, { fontFace: HEAD, bold: true, fontSize: T(23), color: "FFFFFF" });
    text(s, d, tx, y + 54, 674 - (tx - x) - 20, 52, { fontSize: T(17.5), color: C.darkTxt });
  }));
  rrect(s, 96, 642, 1408, 66, C.jade, { r: 0.12 });
  text(s, "●  Probado en real: QR CoDi de $0.01 pagado desde app bancaria → webhook firmado verificado en AWS → GET /transaction = PAID.", 120, 642, 1370, 66, { fontSize: T(19.5), bold: true, color: "FFFFFF", valign: "middle" });
  foot(s, "Webhook, confirmación y conciliación verificados contra Pey real", 4, true);
  s.addNotes("Pago real de $0.01 con QR CoDi; webhook firmado verificado; GET /transaction = PAID; cada pago se amarra a su QR por payableId.");
}

// ---------- 5 seguro y legal ----------
{
  const s = pres.addSlide();
  s.background = { color: C.cream };
  scallopTop(s);
  kicker(s, "Seguro y legal");
  title(s, "No guardamos dinero.\nPor diseño, no por promesa.");
  rrect(s, 96, 314, 660, 376, C.paper, { line: C.line, r: 0.18 });
  text(s, "RUTA DE CADA CUOTA", 136, 350, 500, 24, { fontSize: T(18), bold: true, color: C.muted, charSpacing: 1.5 });
  const nodes = [["Quien paga", "su app bancaria", C.berrySoft, C.berryD], ["CoDi", "vía Pey", C.sand, C.ink], ["Quien recibe", "su propia CLABE", C.jadeSoft, C.jade]];
  nodes.forEach(([h, sm, bg, fg], i) => {
    const x = 136 + i * 214;
    rrect(s, x, 398, 160, 100, bg, { r: 0.1 });
    text(s, h, x, 410, 160, 50, { fontFace: HEAD, bold: true, fontSize: T(22), color: fg, align: "center", valign: "middle" });
    text(s, sm, x, 458, 160, 28, { fontSize: T(15), bold: true, color: C.muted, align: "center" });
    if (i < 2) text(s, "→", x + 160, 420, 54, 50, { fontFace: HEAD, bold: true, fontSize: T(34), color: C.berry, align: "center", valign: "middle" });
  });
  rrect(s, 136, 530, 580, 124, C.paper, { line: "D9C9B3", dash: true, r: 0.1 });
  text(s, [
    { text: "Tanda Clara " }, { text: "no recibe", options: { strike: "sngStrike", bold: true, color: C.berryD } }, { text: ", " },
    { text: "no concentra", options: { strike: "sngStrike", bold: true, color: C.berryD } }, { text: " y " },
    { text: "no custodia", options: { strike: "sngStrike", bold: true, color: C.berryD } },
    { text: " fondos: solo dispersión directa a cada integrante. No presta y no cobra intereses." },
  ], 160, 546, 540, 96, { fontSize: T(20), color: C.muted, valign: "middle" });
  const checks = [
    ["Libro público sin datos sensibles", "Nombres abreviados y clave de rastreo. Nunca teléfonos ni CLABEs."],
    ["620 pruebas automatizadas en verde", "En memoria, en DynamoDB simulado, síntesis CDK y casos adversarios."],
    ["Revisión de seguridad independiente", "Todos los hallazgos de severidad alta y media, corregidos."],
    ["AWS endurecido", "Secrets Manager, WAF por IP, CSP en CloudFront, IAM mínimo, logs sin PII."],
  ];
  checks.forEach(([h, p], i) => {
    const y = 316 + i * 96;
    circle(s, 836, y + 20, 20, C.jade, "✓", { fs: 22 });
    text(s, h, 876, y, 630, 34, { fontFace: HEAD, bold: true, fontSize: T(25), color: i === 1 ? C.jade : C.ink });
    text(s, p, 876, y + 36, 630, 50, { fontSize: T(19), color: C.muted });
  });
  foot(s, TAG, 5);
  s.addNotes("Las reglas (§7) prohíben concentrar pagos de terceros y permiten la dispersión directa. Tanda Clara solo opera en modo directo.");
}

// ---------- 6 demo ----------
{
  const s = pres.addSlide();
  s.background = { color: C.cream };
  scallopTop(s);
  kicker(s, "La app");
  title(s, "Se entiende en diez segundos.", 132, 80);
  const shots = [
    ["mobile-05b-invitacion-unirse", "Unirse", "Revisas cuota y lugar antes de entrar."],
    ["mobile-06-pagar-qr", "Pagar", "QR CoDi por el monto exacto."],
    ["mobile-07b-libro-fila-verde", "Verde sola", "Webhook + clave de rastreo."],
    ["mobile-09-confirmar-recibi", "\"Recibí\"", "Se cierra la ronda y abre la siguiente."],
  ];
  shots.forEach(([f, h, p], i) => {
    const x = 96 + i * 352, y = 232, w = 300, ih = 500;
    rrect(s, x, y, w + 16, ih + 16, C.ink, { r: 0.2 });
    s.addImage({ path: path.join(HERE, "assets", f + ".jpg"), x: P(x + 8), y: P(y + 8), w: P(w), h: P(ih), altText: h });
    text(s, h, x, 762, 320, 30, { fontFace: HEAD, bold: true, fontSize: T(22) });
    text(s, p, x, 794, 320, 26, { fontSize: T(16), color: C.muted });
  });
  text(s, "Capturas reales de la app en entorno de desarrollo (pago simulado, montos de ejemplo).", 96, 846, 1100, 22, { fontSize: T(15), color: C.muted });
  text(s, "6 / 8", 1300, 846, 204, 22, { fontSize: T(16), bold: true, color: C.muted, align: "right" });
}

// ---------- 7 impacto ----------
{
  const s = pres.addSlide();
  s.background = { color: C.cream };
  scallopTop(s);
  kicker(s, "Impacto");
  title(s, "Para quien ya ahorra en tanda,\ncon lo que ya tiene en su banco.");
  rrect(s, 96, 300, 676, 390, C.paper, { line: C.line, r: 0.16 });
  text(s, "Por qué importa", 134, 330, 600, 44, { fontFace: HEAD, bold: true, fontSize: T(32) });
  const why = [
    "La tanda es la 2.ª forma de ahorro informal en México (ENIF 2024).",
    "Sin cuenta nueva ni app que instalar: CoDi ya está en la app del banco.",
    "Sin custodia no hay a quién confiarle el dinero ni quién desaparezca con él.",
    "Cada ronda deja evidencia: quién pagó, cuándo y con qué clave de rastreo.",
  ];
  text(s, why.map((t, i) => ({ text: t, options: { bullet: { indent: 18 }, breakLine: i < why.length - 1, paraSpaceAfter: 10 } })),
    134, 390, 610, 280, { fontSize: T(21), color: C.ink });
  rrect(s, 828, 300, 676, 390, C.berry, { r: 0.16 });
  text(s, "Siguiente paso", 866, 330, 600, 44, { fontFace: HEAD, bold: true, fontSize: T(32), color: "FFFFFF" });
  const next = [
    ["Piloto con tandas reales: oficinas, familias, vecinos.", "Empezamos con montos bajos y grupos de 3 a 12."],
    ["Historial de puntualidad que cada integrante pueda mostrar.", "La app ya calcula \"% puntual\" por integrante."],
    ["Confirmación formal de cumplimiento con Pey.", "Operamos solo con dispersión directa."],
  ];
  next.forEach(([h, sm], i) => {
    const y = 396 + i * 84;
    circle(s, 872, y + 13, 6, C.gold);
    text(s, h, 894, y, 590, 30, { fontSize: T(21), color: "FFFFFF" });
    text(s, sm, 894, y + 32, 590, 26, { fontSize: T(17), color: C.pinkTxt });
  });
  foot(s, TAG, 7);
}

// ---------- 8 equipo + bounties ----------
{
  const s = pres.addSlide();
  s.background = { color: C.cream };
  scallopTop(s);
  kicker(s, "Equipo y bounties");
  title(s, "El mismo motor de cobro, también para tiendas.", 132, 80);
  const team = [["S", "Saul Wade", "Producto, backend, integración con Pey, front-end y bounties", C.berry], ["✓", "Equipo de 1 persona", "Asistencia de IA declarada (Claude) · github.com/saulwade", C.jade]];
  team.forEach(([a, h, p, col], i) => {
    const y = 238 + i * 112;
    rrect(s, 96, y, 584, 96, C.paper, { line: C.line, r: 0.12 });
    circle(s, 148, y + 48, 30, col, a, { fs: 26 });
    text(s, h, 196, y + 18, 470, 32, { fontFace: HEAD, bold: true, fontSize: T(25) });
    text(s, p, 196, y + 54, 470, 28, { fontSize: T(18), color: C.muted });
  });
  text(s, [
    { text: "Pruébala:", options: { breakLine: true } },
    { text: "d2zs3p9aqz129r.cloudfront.net", options: { hyperlink: { url: "https://d2zs3p9aqz129r.cloudfront.net" } } },
  ], 96, 470, 640, 90, { fontFace: HEAD, bold: true, fontSize: T(30), color: C.berry });
  const bt = [
    ["WordPress", "Plugin para WooCommerce: el checkout muestra un QR CoDi y el pedido se marca pagado con el webhook.", C.wp],
    ["Shopify", "App con QR CoDi en la página de gracias; marca el pedido como pagado al confirmarse.", C.sh],
  ];
  bt.forEach(([h, p, col], i) => {
    const x = 734 + i * 386;
    rrect(s, x, 238, 366, 192, col, { r: 0.14 });
    text(s, h, x + 26, 262, 320, 40, { fontFace: HEAD, bold: true, fontSize: T(28), color: "FFFFFF" });
    text(s, p, x + 26, 310, 320, 110, { fontSize: T(18), color: "EAF3F8" });
  });
  rrect(s, 734, 450, 752, 112, C.ink, { r: 0.12 });
  text(s, [
    { text: "Mismo backend: ", options: { bold: true, color: C.gold } },
    { text: "AWS CDK · Lambda en Python · API Gateway · DynamoDB · CloudFront · WAF. Órdenes con webhook firmado, GET /transaction, expiración y conciliación." },
  ], 758, 462, 708, 90, { fontSize: T(19), color: "FFFFFF", valign: "middle" });
  rrect(s, 96, 716, 1408, 92, C.berry, { r: 0.14 });
  text(s, [
    { text: "Tandas con CoDi. " }, { text: "Sin custodia. ", options: { color: C.gold } }, { text: "Con evidencia." },
  ], 132, 716, 1360, 92, { fontFace: HEAD, bold: true, fontSize: T(40), color: "FFFFFF", valign: "middle" });
  foot(s, "Hackatón México 2026 · Pey / CoDi", 8);
}

pres.writeFile({ fileName: path.join(HERE, "tanda-clara.pptx") }).then((f) => console.log("ok:", f));
