/*
 * Tanda Clara — front estático (vanilla JS, sin dependencias).
 * Regla anti-XSS: NUNCA se usa innerHTML con datos; todo se construye con createElement/textContent.
 * Contrato: docs/CONTRACTS.md (API HTTP). Tolera campos extra y formatos de token distintos.
 */
(function () {
  'use strict';

  // ======================================================================= Config
  const LOCAL_HOST = /^(localhost|127\.0\.0\.1|\[::1\]|.+\.localhost|.+\.test)$/i;
  // Prioridad: ?api= (solo dev local) > window.TANDA_CONFIG.apiBase (config.js del deploy) > window.TANDA_API_BASE > mismo origen.
  const API_BASE = (function resolveApiBase() {
    const cfg = window.TANDA_CONFIG && typeof window.TANDA_CONFIG === 'object' ? window.TANDA_CONFIG : {};
    let base = String(cfg.apiBase || window.TANDA_API_BASE || '').trim();
    try {
      const qp = new URLSearchParams(location.search).get('api');
      if (qp) {
        const u = new URL(qp);
        const okProto = u.protocol === 'http:' || u.protocol === 'https:';
        if (okProto && (LOCAL_HOST.test(location.hostname) || LOCAL_HOST.test(u.hostname))) base = u.origin + u.pathname;
        else console.warn('Tanda Clara: se ignoró ?api= (solo se permite en desarrollo local).');
      }
    } catch (_) { /* URL inválida: se ignora */ }
    return base.replace(/\/+$/, '');
  })();

  const POLL_MS = 4000;
  const POLL_MAX_MS = 30000;
  const GRACE_DAYS = 2; // igual que el default del backend (grace_days); el ledger aún no lo expone
  const REDUCED_MOTION = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  // ======================================================================= DOM helpers (sin innerHTML)
  const $ = (sel, root) => (root || document).querySelector(sel);

  function h(tag, props, ...kids) {
    const el = document.createElement(tag);
    if (props) {
      for (const [k, v] of Object.entries(props)) {
        if (v == null || v === false) continue;
        if (k === 'class') el.className = v;
        else if (k === 'text') el.textContent = String(v);
        else if (k === 'dataset') Object.assign(el.dataset, v);
        else if (k === 'style') for (const [sk, sv] of Object.entries(v)) el.style.setProperty(sk, sv);
        else if (k.startsWith('on') && typeof v === 'function') el.addEventListener(k.slice(2), v);
        else if (k === 'href') el.setAttribute('href', safeHref(v));
        else if (k === 'value' || k === 'checked' || k === 'disabled' || k === 'hidden' || k === 'open') el[k] = v;
        else el.setAttribute(k, v === true ? '' : String(v));
      }
    }
    append(el, kids);
    return el;
  }
  function append(el, kids) {
    for (const kid of kids.flat(Infinity)) {
      if (kid == null || kid === false) continue;
      el.appendChild(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    }
    return el;
  }
  function safeHref(v) {
    const s = String(v);
    if (s.startsWith('#') || /^https?:\/\//i.test(s)) return s;
    return '#/';
  }
  const SVG_NS = 'http://www.w3.org/2000/svg';
  function s(tag, attrs, ...kids) {
    const el = document.createElementNS(SVG_NS, tag);
    for (const [k, v] of Object.entries(attrs || {})) if (v != null) el.setAttribute(k, String(v));
    for (const kid of kids.flat()) if (kid) el.appendChild(kid instanceof Node ? kid : document.createTextNode(String(kid)));
    return el;
  }
  const ICONS = {
    check: 'M5 12.5l4.5 4.5L19 7.5',
    clock: 'M12 7v5l3 2M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z',
    alert: 'M12 8v5M12 16.5v.5M10.3 3.9L2.4 17.6A2 2 0 0 0 4.1 20.6h15.8a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z',
    info: 'M12 11v6M12 7.5v.5M12 21a9 9 0 1 1 0-18 9 9 0 0 1 0 18z',
    copy: 'M9 9h10v11H9zM5 15V4h10',
    share: 'M12 3v12M7 8l5-5 5 5M5 13v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6',
    qr: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2zM14 18h2M18 14h2',
    back: 'M15 18l-6-6 6-6',
    plus: 'M12 5v14M5 12h14',
    door: 'M14 4h5v16h-5M10 8l4 4-4 4M14 12H3',
    flag: 'M5 21V4M5 4h11l-2 4 2 4H5',
    play: 'M7 5l12 7-12 7z',
    phone: 'M8 2h8a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zM11 18h2',
    chat: 'M21 12a8.5 8.5 0 0 1-12.6 7.4L3 21l1.6-5.2A8.5 8.5 0 1 1 21 12z',
    lock: 'M6 11h12v10H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11M12 15v2',
    eye: 'M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12zM12 15a3 3 0 1 0 0-6 3 3 0 0 0 0 6z',
    gift: 'M4 11h16v10H4zM3 7h18v4H3zM12 7v14M12 7c-1.5-3-5-3.5-5-1.2C7 7 9.5 7 12 7zM12 7c1.5-3 5-3.5 5-1.2C17 7 14.5 7 12 7z',
  };
  function icon(name, cls) {
    return s('svg', { viewBox: '0 0 24 24', class: cls || null, 'aria-hidden': 'true', focusable: 'false' },
      s('path', { d: ICONS[name], fill: 'none', stroke: 'currentColor', 'stroke-width': '2', 'stroke-linecap': 'round', 'stroke-linejoin': 'round' }));
  }

  // ======================================================================= Formato
  const MXN = new Intl.NumberFormat('es-MX', { style: 'currency', currency: 'MXN' });
  const money = (n) => MXN.format(Number(n) || 0);
  const FREQ = { weekly: 'Semanal', biweekly: 'Quincenal', monthly: 'Mensual' };
  const FREQ_UNIT = { weekly: 'cada semana', biweekly: 'cada quincena', monthly: 'cada mes' };
  const freqLabel = (f) => FREQ[f] || String(f || '');
  function parseDay(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(String(iso || ''));
    return m ? new Date(+m[1], +m[2] - 1, +m[3]) : null;
  }
  function fmtDay(iso) {
    const d = parseDay(iso);
    return d ? d.toLocaleDateString('es-MX', { weekday: 'short', day: 'numeric', month: 'short' }) : '';
  }
  function fmtShort(iso) {
    const d = parseDay(iso);
    return d ? d.toLocaleDateString('es-MX', { day: 'numeric', month: 'short' }) : '';
  }
  function fmtTs(ts) {
    const n = Number(ts);
    if (!n) return '';
    const d = new Date(n < 1e12 ? n * 1000 : n);
    return d.toLocaleString('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  }
  function todayIso() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  const initials = (name) => String(name || '?').trim().charAt(0).toUpperCase() || '?';

  // ======================================================================= CLABE / teléfono
  function clabeCheckDigit(first17) {
    const W = [3, 7, 1];
    let sum = 0;
    for (let i = 0; i < 17; i++) sum += (Number(first17[i]) * W[i % 3]) % 10;
    return (10 - (sum % 10)) % 10;
  }
  const isValidClabe = (c) => /^\d{18}$/.test(c) && clabeCheckDigit(c.slice(0, 17)) === Number(c[17]);
  // Solo para orientar al usuario (no se envía): código de banco = 3 primeros dígitos.
  const BANKS = {
    '002': 'Banamex', '012': 'BBVA', '014': 'Santander', '021': 'HSBC', '030': 'BanBajío', '036': 'Inbursa',
    '044': 'Scotiabank', '058': 'Banregio', '062': 'Afirme', '072': 'Banorte', '127': 'Banco Azteca',
    '137': 'BanCoppel', '638': 'Nu México', '646': 'STP', '722': 'Mercado Pago',
  };
  const digits = (v) => String(v || '').replace(/\D+/g, '');
  // Mismas reglas que el backend (tanda_core/validation.py): así el error sale junto al campo y no como 400 genérico.
  // Los nombres son públicos: sin emojis, sin comillas y con pocos dígitos (que no quepa un teléfono ni una CLABE).
  const cleanText = (v) => String(v || '').normalize('NFC').replace(/\s+/g, ' ').trim();
  const TANDA_NAME_RE = /^[\p{L}\p{N} .,'´’\-#&()!¡?¿/:+]+$/u;
  const PERSON_NAME_RE = /^[\p{L}\p{N}][\p{L}\p{N} .'´’\-]*$/u;
  const countDigits = (v) => (v.match(/\p{Nd}/gu) || []).length;
  function tandaNameError(n) {
    const len = [...n].length;
    if (len < 2 || len > 60) return 'Ponle un nombre de 2 a 60 caracteres.';
    if (!TANDA_NAME_RE.test(n)) return 'Usa solo letras, números, espacios y signos básicos (. , - # & ( ) ! ? : /). Sin emojis ni comillas.';
    if (countDigits(n) > 6) return 'El nombre se ve en el libro público: usa máximo 6 números (nada de teléfonos ni cuentas).';
    return '';
  }
  function personNameError(n) {
    const len = [...n].length;
    if (len < 2 || len > 60) return 'Escribe tu nombre (2 a 60 caracteres).';
    if (!PERSON_NAME_RE.test(n) || !/\p{L}/u.test(n)) return 'Usa solo letras, espacios, punto, guion y apóstrofo. Sin emojis.';
    if (countDigits(n) > 4) return 'Tu nombre se ve en el libro público: usa máximo 4 números.';
    return '';
  }

  // ======================================================================= Almacenamiento local
  // Por tanda: {memberId, token, slot, name, clabeLast4, isOrganizer, tandaName}. Sin teléfono ni CLABE completa.
  const STORE_KEY = 'tandaClara:v1';
  function loadStore() {
    try {
      const v = JSON.parse(localStorage.getItem(STORE_KEY) || '{}');
      return { members: v.members || {}, created: v.created || {}, seen: v.seen || {} };
    } catch (_) {
      return { members: {}, created: {}, seen: {} };
    }
  }
  function saveStore(st) {
    try { localStorage.setItem(STORE_KEY, JSON.stringify(st)); } catch (_) { /* modo privado */ }
  }
  const getMe = (tid) => loadStore().members[tid] || null;
  function setMe(tid, data) {
    const st = loadStore();
    st.members[tid] = Object.assign({}, st.members[tid], data);
    saveStore(st);
  }
  function markSeen(tid, name) {
    const st = loadStore();
    st.seen[tid] = { name: String(name || '').slice(0, 60), at: Date.now() };
    if (st.members[tid]) st.members[tid].tandaName = st.seen[tid].name;
    saveStore(st);
  }

  // ======================================================================= API
  class ApiError extends Error {
    constructor(code, message, status, retryAfter, extra) {
      super(message || code);
      this.code = code;
      this.detail = message || '';
      this.status = status || 0;
      this.retryAfter = Number(retryAfter) > 0 ? Math.min(3600, Math.ceil(Number(retryAfter))) : 0;
      this.extra = extra || {};
    }
  }
  async function api(path, opts) {
    const o = opts || {};
    const headers = { Accept: 'application/json' };
    if (o.body !== undefined) headers['Content-Type'] = 'application/json';
    if (o.auth) {
      headers['X-Member-Id'] = String(o.auth.memberId || '');
      headers['X-Member-Token'] = String(o.auth.token || '');
    }
    const ctrl = new AbortController();
    const timer = setTimeout(() => ctrl.abort(), o.timeout || 15000);
    let res;
    try {
      res = await fetch(API_BASE + path, {
        method: o.method || 'GET', headers, body: o.body !== undefined ? JSON.stringify(o.body) : undefined,
        signal: ctrl.signal, cache: 'no-store', credentials: 'omit', referrerPolicy: 'no-referrer',
      });
    } catch (e) {
      throw new ApiError(e && e.name === 'AbortError' ? 'timeout' : 'network');
    } finally {
      clearTimeout(timer);
    }
    let data = null;
    try { data = await res.json(); } catch (_) { data = null; }
    if (!res.ok) {
      const code = data && typeof data.error === 'string' ? data.error : `http_${res.status}`;
      const ra = (data && data.retryAfterSeconds) || res.headers.get('retry-after');
      throw new ApiError(code, data && typeof data.message === 'string' ? data.message : '', res.status, ra, data);
    }
    return data || {};
  }

  // Si el backend rota el token (B puede agregarlo), guardamos el nuevo sin romper nada.
  // El token es opaco (hoy "v1.<exp>.<gen>.<hmac>", 90 días): nunca lo interpretamos, solo guardamos sus fechas.
  function tokenTimes(data) {
    const exp = Number(data.memberTokenExpiresAt || data.tokenExpiresAt) || null;
    const ra = Number(data.refreshAfter) || (exp ? exp - 15 * 86400 : null);
    return { tokenExpiresAt: exp, tokenRefreshAfter: ra };
  }
  function absorbToken(tid, data) {
    if (!data || typeof data !== 'object') return;
    const tok = data.memberToken || (data.auth && data.auth.token);
    if (typeof tok === 'string' && tok.length > 8) setMe(tid, Object.assign({ token: tok }, tokenTimes(data)));
  }
  let rotating = null;
  async function ensureFreshToken(tid) {
    const me = getMe(tid);
    if (!me || !me.memberId) return;
    const now = Date.now() / 1000;
    if (!me.tokenRefreshAfter || now < me.tokenRefreshAfter) return;
    if (me.tokenExpiresAt && now >= me.tokenExpiresAt) return; // ya venció: el servidor responderá token_expired
    if (rotating) return rotating;
    rotating = api(`/tandas/${encodeURIComponent(tid)}/members/${encodeURIComponent(me.memberId)}/token`, { method: 'POST', body: {}, auth: me })
      .then((d) => absorbToken(tid, d))
      .catch(() => { /* se reintenta en la próxima carga */ })
      .finally(() => { rotating = null; });
    return rotating;
  }

  const ERRORS = {
    network: 'No pudimos conectar con el servidor. Revisa tu internet e inténtalo de nuevo.',
    timeout: 'El servidor tardó demasiado en responder. Inténtalo de nuevo en un momento.',
    not_found: 'No encontramos lo que buscabas.',
    internal: 'Algo falló de nuestro lado. Inténtalo de nuevo en un momento.',
    unauthorized: 'No pudimos confirmar que eres integrante de esta tanda. Ábrela desde el mismo celular con el que te uniste o pide a quien organiza que te reenvíe tu acceso.',
    token_expired: 'Tu acceso venció. Pide a quien organiza que te reenvíe tu acceso.',
    not_organizer: 'Solo quien organiza la tanda puede hacer esto.',
    already_confirmed: 'Esta ronda ya estaba confirmada como recibida.',
    phone_already_joined: 'Ese celular ya está en esta tanda. Cada integrante usa su propio número.',
    round_not_disputable: 'Esta ronda ya no se puede reportar.',
    bad_json: 'Los datos enviados no son válidos. Recarga la página e inténtalo de nuevo.',
    bad_slot: 'Ese lugar no es válido.',
    bad_start_date: 'La fecha de inicio debe estar entre hace un mes y dentro de un año.',
    bad_note: 'El reporte puede tener hasta 300 caracteres.',
    bad_round: 'Esa ronda no es válida.',
    body_too_large: 'Los datos son demasiado largos.',
    rate_limited: 'Demasiados intentos seguidos. Espera un momento.',
    pey_unavailable: 'CoDi (Pey) no responde en este momento.',
    pey_rate_limited: 'CoDi (Pey) está recibiendo muchas solicitudes.',
    pey_unknown_outcome: 'No supimos si CoDi generó tu cobro. Para no duplicarlo, espera un momento.',
    charge_in_doubt: 'Estamos verificando un cobro anterior para no duplicarlo. Espera un momento.',
    pey_auth_failed: 'El servicio de cobros no está disponible (configuración). Avisa a quien organiza.',
    pey_bad_response: 'CoDi respondió algo inesperado. Inténtalo de nuevo en un minuto.',
    charge_not_allowed: 'Este cobro supera el límite de seguridad de la app.',
    tanda_not_found: 'No encontramos esa tanda. Revisa el link o el código.',
    round_not_found: 'Esa ronda no existe en esta tanda.',
    contribution_not_found: 'En esta ronda no tienes cuota que pagar (a quien recibe no le toca pagar).',
    bad_name: 'Revisa el nombre: de 2 a 60 caracteres, solo letras, números y signos básicos (sin emojis), y sin teléfonos ni números de cuenta.',
    bad_amount: 'La cuota debe ser de $0.01 a $50,000 (máximo 2 decimales).',
    bad_frequency: 'Elige si la tanda es semanal, quincenal o mensual.',
    bad_mode: 'Elige cómo se cobra la tanda.',
    bad_max_members: 'Una tanda necesita de 2 a 30 integrantes.',
    tanda_not_open: 'Esta tanda ya empezó: los lugares se cerraron para evitar lugares revendidos.',
    consent_required: 'Para unirte necesitas aceptar el aviso de privacidad y las reglas.',
    bad_phone: 'El celular debe tener 10 dígitos.',
    tanda_full: 'Esta tanda ya está completa.',
    slot_taken: 'Ese lugar ya lo tomó alguien más. Intenta de nuevo.',
    bad_clabe: 'La CLABE no es válida: son 18 dígitos y el último es de verificación.',
    tanda_not_full: 'Todavía faltan integrantes para poder iniciar.',
    accounts_not_active: 'Algunas CLABEs aún se están activando en CoDi (puede tardar hasta 5 días hábiles).',
    round_not_collecting: 'Esta ronda no está recibiendo pagos en este momento.',
    already_paid: '¡Ya pagaste esta cuota! No necesitas hacer nada más.',
    recipient_account_not_active: 'La CLABE de quien recibe aún no está activa en CoDi. Inténtalo más tarde.',
    not_recipient: 'Solo quien recibe esta ronda puede hacer esto.',
    round_not_funded: 'Aún no llegan todas las cuotas de esta ronda.',
    pey_charge_failed: 'CoDi rechazó generar tu QR de cobro. Inténtalo de nuevo en un minuto.',
    pey_bank_account_failed: 'No pudimos registrar tu CLABE en CoDi. Revisa que sea correcta y que tu banco opere CoDi.',
    pey_not_configured: 'El servicio de cobros no está configurado todavía.',
    pey_verify_failed: 'No pudimos confirmar el pago con CoDi. Lo reintentaremos solos.',
    mode_not_allowed: 'Las tandas solo pueden cobrar directo a la CLABE de quien recibe cada ronda.',
    push_in_doubt: 'No supimos si tu banco recibió la solicitud anterior. Revisa tu app del banco o paga con el QR.',
    pey_push_failed: 'CoDi no pudo mandar la solicitud a tu celular (tu banco quizá no la recibe). Paga con el QR.',
    push_not_available: 'No tenemos tu celular para mandarte la solicitud. Paga con el QR.',
  };
  const DETAIL_OK = new Set(['tanda_not_full', 'bad_max_members']);
  function humanError(err) {
    if (!(err instanceof ApiError)) return { title: 'Algo salió mal', text: ERRORS.internal };
    let text = ERRORS[err.code];
    if (!text) {
      if (err.status >= 500) text = ERRORS.internal;
      else if (err.status === 401 || err.status === 403) text = ERRORS.unauthorized;
      else text = 'No se pudo completar la acción. Revisa los datos e inténtalo de nuevo.';
    }
    if (DETAIL_OK.has(err.code) && err.detail && err.detail !== err.code) text += ` (${err.detail})`;
    if (err.retryAfter) text += ` Puedes reintentar en ${err.retryAfter} s.`;
    return { title: err.code === 'already_paid' ? 'Listo' : 'No se pudo completar', text };
  }

  // ======================================================================= Avisos accesibles
  function announce(msg, assertive) {
    const el = $(assertive ? '#alert' : '#live');
    el.textContent = '';
    setTimeout(() => { el.textContent = msg; }, 50);
  }
  function toast(msg, kind) {
    const box = $('#toasts');
    const t = h('div', { class: `toast${kind ? ' toast--' + kind : ''}`, text: msg });
    box.appendChild(t);
    announce(msg, kind === 'err');
    setTimeout(() => t.remove(), 4200);
  }
  function notice(kind, title, text) {
    const ic = kind === 'error' ? 'alert' : kind === 'ok' ? 'check' : kind === 'warn' ? 'alert' : 'info';
    return h('div', { class: `notice notice--${kind}`, role: kind === 'error' ? 'alert' : null },
      icon(ic), h('div', null, title ? h('b', { text: title }) : null, text ? h('span', { text }) : null));
  }
  function errorBox(err) {
    const e = humanError(err);
    return notice(err && err.code === 'already_paid' ? 'ok' : 'error', e.title, e.text);
  }
  function confetti() {
    if (REDUCED_MOTION) return;
    const colors = ['#B0174F', '#0B7257', '#E7B416', '#5F3596', '#F08A4B', '#1A9A76'];
    const box = h('div', { class: 'confetti', 'aria-hidden': 'true' });
    for (let i = 0; i < 70; i++) {
      box.appendChild(h('i', {
        style: {
          '--x': `${Math.random() * 100}vw`, '--c': colors[i % colors.length], '--r': `${Math.random() * 360}deg`,
          '--dx': `${(Math.random() - 0.5) * 30}vw`, '--d': `${1.6 + Math.random() * 1.4}s`, '--delay': `${Math.random() * 0.4}s`,
        },
      }));
    }
    document.body.appendChild(box);
    setTimeout(() => box.remove(), 3600);
  }
  async function copyText(text, okMsg) {
    try {
      await navigator.clipboard.writeText(text);
      toast(okMsg || 'Copiado', 'ok');
    } catch (_) {
      toast('No se pudo copiar automáticamente. Mantén presionado el texto para copiarlo.', 'err');
    }
  }

  // ======================================================================= Diálogos
  function openDialog(build) {
    const dlg = h('dialog', { 'aria-modal': 'true' });
    const close = () => { dlg.close(); };
    dlg.addEventListener('close', () => setTimeout(() => dlg.remove(), 0));
    dlg.appendChild(build(close));
    document.body.appendChild(dlg);
    dlg.showModal();
    return dlg;
  }
  function confirmDialog({ title, text, okText, okClass, input, cancelText, okIcon }) {
    return new Promise((resolve) => {
      let result = null;
      openDialog((close) => {
        const id = 'dlg-' + Math.random().toString(36).slice(2, 8);
        let field = null;
        if (input === 'date') field = h('input', { class: 'input', type: 'date', id: id + '-in', value: todayIso(), required: true });
        if (input === 'note') field = h('textarea', { class: 'input', id: id + '-in', maxlength: '300', placeholder: 'Ej. Me llegó menos dinero / no me ha llegado la cuota de Beto' });
        const form = h('form', {
          class: 'dlg', method: 'dialog', 'aria-labelledby': id,
          onsubmit: (e) => {
            e.preventDefault();
            result = field ? field.value : true;
            close();
          },
        },
        h('h2', { id, text: title }),
        text ? h('p', { class: 'muted', text }) : null,
        field ? h('div', { class: 'field' }, h('label', { for: id + '-in', text: input === 'date' ? 'Fecha de la primera ronda' : 'Cuéntanos qué pasó (opcional)' }), field) : null,
        h('div', { class: 'dlg__actions' },
          h('button', { type: 'button', class: 'btn', onclick: () => close(), text: cancelText || 'Cancelar' }),
          h('button', { type: 'submit', class: `btn ${okClass || 'btn--primary'}` }, okIcon ? icon(okIcon) : null, okText || 'Aceptar')));
        return form;
      }).addEventListener('close', () => resolve(result));
    });
  }

  // ======================================================================= Poller con backoff
  function poller(fn, base, max) {
    let delay = base, timer = null, stopped = false, busy = false;
    async function tick() {
      if (stopped || busy) return;
      if (document.hidden || !navigator.onLine) return schedule(base);
      busy = true;
      try { await fn(); delay = base; } catch (_) { delay = Math.min(max, delay * 2); }
      busy = false;
      schedule(delay);
    }
    function schedule(d) { clearTimeout(timer); if (!stopped) timer = setTimeout(tick, d); }
    const wake = () => { if (!document.hidden && !stopped) { clearTimeout(timer); tick(); } };
    document.addEventListener('visibilitychange', wake);
    window.addEventListener('online', wake);
    schedule(base);
    return {
      stop() { stopped = true; clearTimeout(timer); document.removeEventListener('visibilitychange', wake); window.removeEventListener('online', wake); },
      now: wake,
    };
  }

  // ======================================================================= Lógica de estados
  function isLate(round) {
    const due = parseDay(round && round.dueDate);
    if (!due) return false;
    const limit = new Date(due.getFullYear(), due.getMonth(), due.getDate() + GRACE_DAYS + 1);
    return Date.now() >= limit.getTime();
  }
  function contribState(c, round) {
    const st = String(c.status || '');
    if (st === 'paid') return c.onTime === false ? { cls: 'paid', label: 'Pagada con atraso' } : { cls: 'paid', label: 'Pagada' };
    if (st === 'mismatch') return { cls: 'late', label: 'Monto distinto' };
    if (st === 'pending') {
      if (round && round.status === 'collecting' && isLate(round)) return { cls: 'late', label: 'Atrasada' };
      return { cls: 'pending', label: 'Pendiente' };
    }
    return { cls: 'neutral', label: st || 'Sin estado' };
  }
  const ROUND_STATE = {
    pending: { cls: 'neutral', label: 'Por iniciar' },
    collecting: { cls: 'pending', label: 'Juntando cuotas' },
    funded: { cls: 'funded', label: 'Fondeada' },
    closed: { cls: 'closed', label: 'Entregada' },
    disputed: { cls: 'dispute', label: 'En disputa' },
  };
  const roundState = (r) => ROUND_STATE[r && r.status] || { cls: 'neutral', label: String((r && r.status) || '') };
  const TANDA_STATE = {
    open: { cls: 'open', label: 'Juntando integrantes' },
    active: { cls: 'info', label: 'En curso' },
    completed: { cls: 'paid', label: 'Terminada' },
    cancelled: { cls: 'late', label: 'Cancelada' },
  };
  const tandaState = (t) => TANDA_STATE[t && t.status] || { cls: 'neutral', label: String((t && t.status) || '') };
  function chip(state) {
    return h('span', { class: `chip chip--${state.cls}`, text: state.label });
  }
  function potOf(round, tanda) {
    const pot = Number(round && round.potMxn);
    if (pot > 0) return pot;
    return (Number(tanda.contributionMxn) || 0) * Math.max(0, (Number(tanda.maxMembers) || 0) - 1);
  }
  const validId = (id) => typeof id === 'string' && /^[\w-]{1,64}$/.test(id);
  function shareLink(tid) {
    return `${location.origin}${location.pathname}${location.search}#/t/${encodeURIComponent(tid)}`;
  }
  // Lo que hace el Lambda de recordatorios (service._remind_tanda): desde 1 día antes del vencimiento manda una
  // solicitud de cobro CoDi al celular registrado de quien no ha pagado, si no tiene un QR/solicitud vigente.
  const REMINDER_NOTE = 'Si no has pagado, desde un día antes de que venza te puede llegar una solicitud de cobro CoDi a la app de tu banco (no en todos los bancos).';
  const IS_PHONE = !!(window.matchMedia && (window.matchMedia('(max-width: 720px)').matches || window.matchMedia('(hover: none) and (pointer: coarse)').matches));

  // Mensaje "¿Quién falta?" para el grupo: SOLO nombres abreviados públicos (los del libro) y el link. Nunca teléfonos.
  function missingMessage(tid, t, r) {
    const pend = (r.contributions || []).filter((c) => c.status !== 'paid').sort((a, b) => a.slot - b.slot);
    const head = `Tanda "${t.name || ''}" · ronda ${r.round}` + (r.recipient ? ` (recibe #${r.recipient.slot} ${r.recipient.name})` : '');
    const link = shareLink(tid);
    if (!pend.length) return `${head}: ¡ya pagaron todos!\nLibro público: ${link}`;
    const who = pend.map((c) => `• #${c.slot} ${c.name || ''}`.trim()).join('\n');
    return `${head}${r.dueDate ? `, vence ${fmtDay(r.dueDate)}` : ''}.\n` +
      `Falta${pend.length === 1 ? '' : 'n'} de pagar su cuota de ${money(t.contributionMxn)}:\n${who}\n` +
      `Paga con CoDi desde la app (el dinero va directo a quien recibe): ${link}`;
  }
  async function shareToWhatsApp(text) {
    if (IS_PHONE && navigator.share) {
      try { await navigator.share({ text }); return; } catch (e) { if (e && e.name === 'AbortError') return; }
    }
    const w = window.open(`https://wa.me/?text=${encodeURIComponent(text)}`, '_blank', 'noopener,noreferrer');
    if (!w) copyText(text, 'Mensaje copiado. Pégalo en tu grupo de WhatsApp.');
  }

  // Cuenta regresiva amable a la fecha límite de la ronda (por día calendario, hora local).
  function dueInfo(round) {
    const due = parseDay(round && round.dueDate);
    if (!due) return null;
    const now = new Date();
    const today = new Date(now.getFullYear(), now.getMonth(), now.getDate());
    const days = Math.round((due - today) / 86400000);
    if (days > 1) return { cls: days <= 2 ? 'soon' : 'ok', text: `Faltan ${days} días`, days };
    if (days === 1) return { cls: 'soon', text: 'Vence mañana', days };
    if (days === 0) return { cls: 'soon', text: 'Vence hoy', days };
    const ago = days === -1 ? 'Venció ayer' : `Venció hace ${-days} días`;
    if (!isLate(round)) return { cls: 'soon', text: `${ago} · aún a tiempo`, days };
    return { cls: 'late', text: ago, days };
  }
  // Último día con tolerancia (GRACE_DAYS después del vencimiento), en el mismo formato que dueDate.
  function graceEndIso(round) {
    const due = parseDay(round && round.dueDate);
    if (!due) return '';
    const g = new Date(due.getFullYear(), due.getMonth(), due.getDate() + GRACE_DAYS);
    return `${g.getFullYear()}-${String(g.getMonth() + 1).padStart(2, '0')}-${String(g.getDate()).padStart(2, '0')}`;
  }
  // Texto de vencimiento coherente en encabezado, filas y barra de acciones.
  function dueText(round) {
    const d = dueInfo(round);
    if (!d) return '';
    if (d.days >= 0) return `Vence ${fmtDay(round.dueDate)}`;
    if (!isLate(round)) return `Venció el ${fmtDay(round.dueDate)} · aún a tiempo hasta ${fmtDay(graceEndIso(round))}`;
    return `Venció el ${fmtDay(round.dueDate)}`;
  }
  const lcFirst = (txt) => txt.charAt(0).toLowerCase() + txt.slice(1);
  function dueBadge(round) {
    const d = dueInfo(round);
    if (!d) return null;
    return h('span', { class: `due due--${d.cls}` }, icon('clock'), d.text);
  }

  // Pasos del flujo para quien organiza: 1 Crea · 2 Únete · 3 Invita y arranca.
  function flowSteps(active) {
    const steps = ['Crea la tanda', 'Únete tú', 'Invita y arranca'];
    return h('ol', { class: 'flow', 'aria-label': `Paso ${active} de ${steps.length}` },
      steps.map((txt, i) => {
        const n = i + 1;
        const st = n < active ? 'done' : n === active ? 'now' : 'next';
        return h('li', { class: `flow__step flow__step--${st}`, 'aria-current': st === 'now' ? 'step' : null },
          h('span', { class: 'flow__n', 'aria-hidden': 'true' }, st === 'done' ? icon('check') : String(n)),
          h('span', { class: 'flow__t', text: txt }),
          st === 'done' ? h('span', { class: 'sr-only', text: ' (listo)' }) : null);
      }));
  }

  // "¿Por qué es seguro?": la promesa central, en lenguaje simple.
  function safetyCard(compact) {
    const items = [
      ['lock', 'Nadie guarda el dinero', 'Cada pago CoDi va de tu banco directo a la CLABE de quien recibe. Sin intermediarios.'],
      ['check', 'Todo queda a la vista', 'El libro se pone verde con la clave de rastreo de cada pago. Sin capturas de pantalla.'],
      ['eye', 'Tus datos, protegidos', 'En el libro solo se ve tu nombre abreviado. Nunca tu celular ni tu CLABE.'],
    ];
    const list = h('ul', { class: 'safe' }, items.map(([ic, b, t]) =>
      h('li', null, h('span', { class: 'safe__ic', 'aria-hidden': 'true' }, icon(ic)), h('div', null, h('b', { text: b }), h('span', { text: t })))));
    if (compact) {
      return h('details', { class: 'card safe-card' },
        h('summary', null, h('span', { class: 'safe__ic', 'aria-hidden': 'true' }, icon('lock')), h('b', { text: '¿Por qué es seguro?' })), list);
    }
    return h('div', { class: 'card safe-card' }, h('div', { class: 'card__head' }, h('h2', { text: '¿Por qué es seguro?' })), list);
  }

  // Invitación para el grupo de WhatsApp: datos de la tanda + link. Sin teléfonos.
  function inviteMessage(tid, t) {
    const pot = (Number(t.contributionMxn) || 0) * Math.max(0, (Number(t.maxMembers) || 0) - 1);
    return `¡Únete a mi tanda "${t.name || ''}"! 🙌\n` +
      `Cuota: ${money(t.contributionMxn)} ${FREQ_UNIT[t.frequency] || ''} · ${t.maxMembers} personas.\n` +
      `En tu turno recibes ${money(pot)} directo en tu cuenta por CoDi; nadie guarda el dinero.\n` +
      'Ten a la mano tu CLABE y una app de banco con CoDi.\n' +
      `Aparta tu lugar aquí: ${shareLink(tid)}`;
  }

  // ======================================================================= Piezas reutilizables
  function skeletonLedger() {
    return h('div', { class: 'view', 'aria-busy': 'true', 'aria-label': 'Cargando la tanda' },
      h('div', { class: 'card stack' },
        h('div', { class: 'sk sk-line', style: { width: '30%' } }),
        h('div', { class: 'sk sk-title' }),
        h('div', { class: 'row', style: { gap: '18px', 'margin-top': '10px', 'flex-wrap': 'nowrap' } },
          h('div', { class: 'sk sk-circle', style: { flex: 'none' } }),
          h('div', { class: 'stack', style: { flex: '1' } }, h('div', { class: 'sk sk-line' }), h('div', { class: 'sk sk-line', style: { width: '60%' } })))),
      h('div', { class: 'card stack' }, [1, 2, 3].map(() => h('div', { class: 'sk sk-row' }))),
      h('span', { class: 'sr-only', text: 'Cargando…' }));
  }
  function backLink(href, text) {
    return h('a', { class: 'btn btn--ghost btn--sm', href, style: { 'justify-self': 'start', 'margin-left': '-12px' } }, icon('back'), text);
  }
  function emptyState(title, text, actions) {
    return h('div', { class: 'card empty' },
      s('svg', { class: 'empty__art', viewBox: '0 0 96 96', 'aria-hidden': 'true' },
        s('circle', { cx: 48, cy: 48, r: 34, fill: 'none', stroke: 'currentColor', 'stroke-width': 3, 'stroke-dasharray': '6 8', opacity: '.5' }),
        s('circle', { cx: 48, cy: 14, r: 8, fill: 'currentColor' }),
        s('circle', { cx: 78, cy: 62, r: 8, fill: 'currentColor', opacity: '.7' }),
        s('circle', { cx: 18, cy: 62, r: 8, fill: 'currentColor', opacity: '.45' })),
      h('h1', { text: title }), text ? h('p', { class: 'muted', text }) : null, actions || null);
  }

  /* Rueda de la tanda: un punto por lugar. Entregada = jade, actual = rosa (late), próxima = contorno. */
  function tandaRing(data) {
    const t = data.tanda, n = Math.max(1, Number(t.maxMembers) || 1);
    const rounds = data.rounds || [];
    const bySlot = {};
    rounds.forEach((r) => { if (r.recipient) bySlot[r.recipient.slot] = r; });
    const taken = new Set((data.members || []).map((m) => m.slot));
    const R = 76, C = 100, dotR = Math.max(5, Math.min(15, 150 / n));
    const closed = rounds.filter((r) => r.status === 'closed').length;
    const children = [
      s('circle', { cx: C, cy: C, r: R, fill: 'none', stroke: '#EFE4D3', 'stroke-width': 10 }),
    ];
    if (t.status !== 'open' && closed > 0) {
      const frac = closed / n, len = 2 * Math.PI * R;
      children.push(s('circle', {
        cx: C, cy: C, r: R, fill: 'none', stroke: '#0B7257', 'stroke-width': 10, 'stroke-linecap': 'round',
        'stroke-dasharray': `${len * frac} ${len}`, transform: `rotate(-90 ${C} ${C})`, opacity: '.35',
      }));
    }
    for (let i = 0; i < n; i++) {
      const slot = i + 1, a = (-90 + (360 / n) * i) * Math.PI / 180;
      const x = C + R * Math.cos(a), y = C + R * Math.sin(a);
      const r = bySlot[slot];
      let fill = '#fff', stroke = '#D9CBB5', txt = '#57504A', cls = 'ring__dot';
      if (t.status === 'open') {
        if (taken.has(slot)) { fill = '#B0174F'; stroke = '#B0174F'; txt = '#fff'; }
      } else if (r && r.status === 'closed') { fill = '#0B7257'; stroke = '#0B7257'; txt = '#fff'; }
      else if (r && r.round === t.currentRound && t.status === 'active') {
        fill = r.status === 'disputed' ? '#5F3596' : r.status === 'funded' ? '#E7B416' : '#B0174F';
        stroke = fill; txt = r.status === 'funded' ? '#1E1B18' : '#fff'; cls += ' ring__now';
      }
      const g = s('g', { class: cls },
        s('circle', { cx: x.toFixed(1), cy: y.toFixed(1), r: dotR, fill, stroke, 'stroke-width': 2.5 }));
      if (n <= 16) g.appendChild(s('text', { x: x.toFixed(1), y: (y + dotR * 0.36).toFixed(1), 'text-anchor': 'middle', 'font-size': (dotR * 0.95).toFixed(1), 'font-weight': 800, fill: txt }, String(slot)));
      children.push(g);
    }
    let big, small;
    if (t.status === 'open') { big = `${taken.size}/${n}`; small = 'lugares'; }
    else if (t.status === 'completed') { big = '✓'; small = 'completa'; }
    else { big = `${t.currentRound || 0}/${n}`; small = 'ronda'; }
    children.push(s('text', { x: C, y: C + 6, 'text-anchor': 'middle', 'font-size': 34, 'font-weight': 850, fill: '#1E1B18' }, big));
    children.push(s('text', { x: C, y: C + 28, 'text-anchor': 'middle', 'font-size': 14, 'font-weight': 700, fill: '#6E655C' }, small));
    const label = t.status === 'open' ? `${taken.size} de ${n} lugares ocupados` : t.status === 'completed' ? 'Tanda completa' : `Ronda ${t.currentRound} de ${n}`;
    return s('svg', { class: 'ring', viewBox: '0 0 200 200', role: 'img', 'aria-label': label }, children);
  }

  function contribItem(c, round, me, flash) {
    const st = contribState(c, round);
    const mine = me && me.slot === c.slot;
    const sub = [];
    if (c.status === 'paid') {
      if (c.paidAt) sub.push(h('span', { class: 'line', text: `Pagó ${fmtTs(c.paidAt)}` }));
      if (c.trackingKey) sub.push(h('span', { class: 'line' }, 'Rastreo ', h('span', { class: 'trk', text: c.trackingKey })));
    } else if (st.cls === 'late') {
      sub.push(h('span', { text: c.status === 'mismatch' ? 'El monto recibido no coincide; se revisa a mano.' : dueText(round) }));
    } else if (round.status === 'collecting' || round.status === 'pending') {
      sub.push(h('span', { text: dueText(round) || 'Por pagar' }));
    } else {
      sub.push(h('span', { text: 'Sin pagar' }));
    }
    return h('li', {
      class: `item item--${st.cls}${mine ? ' item--me' : ''}${flash ? ' item--flash' : ''}`,
      dataset: { slot: String(c.slot) },
    },
    h('span', { class: 'avatar', 'aria-hidden': 'true' }, c.status === 'paid' ? icon('check') : String(c.slot)),
    h('div', null,
      h('div', { class: 'item__name' }, h('span', { text: `#${c.slot} ${c.name || ''}` }), mine ? h('small', { text: '(tú)' }) : null),
      h('div', { class: 'item__sub' }, sub)),
    chip(st));
  }

  // ======================================================================= Vistas
  // Ilustración decorativa de la portada (solo escritorio): un mini libro de ronda donde el QR de Beto
  // "se paga" y su fila se pone verde. Datos ficticios; aria-hidden porque el texto ya lo explica.
  function heroDemo() {
    const row = (n, name, cls, label) => h('div', { class: `hdemo__row hdemo__row--${cls}` },
      h('span', { class: 'hdemo__av' }, cls === 'paid' ? icon('check') : String(n)),
      h('span', { class: 'hdemo__name', text: `#${n} ${name}` }),
      h('span', { class: 'hdemo__chip' }, h('span', { class: 'hdemo__chip-a', text: 'Pendiente' }), h('span', { class: 'hdemo__chip-b', text: 'Pagada' })));
    const qr = s('svg', { class: 'hdemo__qr', viewBox: '0 0 21 21' },
      [[0, 0], [14, 0], [0, 14]].map(([x, y]) => s('g', null,
        s('rect', { x: x + 0.5, y: y + 0.5, width: 6, height: 6, fill: 'none', stroke: 'currentColor', 'stroke-width': 1 }),
        s('rect', { x: x + 2, y: y + 2, width: 3, height: 3, fill: 'currentColor' }))),
      [[9, 1], [11, 3], [8, 5], [10, 8], [13, 9], [16, 9], [19, 10], [8, 11], [11, 12], [15, 13], [9, 15], [12, 16], [17, 16], [14, 18], [19, 19], [9, 19], [2, 9], [5, 10]]
        .map(([x, y]) => s('rect', { x, y, width: 1.6, height: 1.6, fill: 'currentColor' })));
    return h('div', { class: 'hdemo', 'aria-hidden': 'true' },
      h('div', { class: 'hdemo__phone' },
        qr,
        h('span', { class: 'hdemo__ok' }, icon('check')),
        h('span', { class: 'hdemo__amt', text: '$500.00' })),
      h('div', { class: 'hdemo__card' },
        h('div', { class: 'hdemo__head' }, h('b', { text: 'Ronda 1 · recibe Saul W.' }), h('span', { class: 'hdemo__bar' }, h('i'))),
        row(2, 'Ana G.', 'paid', 'Pagada'),
        row(3, 'Beto R.', 'live', 'Pendiente'),
        h('div', { class: 'hdemo__trk' }, 'Rastreo ', h('span', { text: 'CODI2612…A41F' }))));
  }

  function HomeView() {
    const st = loadStore();
    const mine = Object.entries(st.members);
    const seenOnly = Object.entries(st.seen).filter(([id]) => !st.members[id]);
    const listItems = [];
    mine.forEach(([id, m]) => listItems.push(h('li', null, h('a', { href: `#/t/${encodeURIComponent(id)}` },
      h('span', null, h('b', { text: m.tandaName || (st.seen[id] && st.seen[id].name) || 'Mi tanda' }), h('br'),
        h('span', { class: 'small muted', text: `Tu lugar: #${m.slot}${m.isOrganizer ? ' · organizas' : ''}` })),
      icon('back', 'mylist__chev')))));
    seenOnly.slice(0, 5).forEach(([id, v]) => listItems.push(h('li', null, h('a', { href: `#/t/${encodeURIComponent(id)}` },
      h('span', null, h('b', { text: v.name || id }), h('br'), h('span', { class: 'small muted', text: 'Solo la viste' })),
      icon('back', 'mylist__chev')))));

    const el = h('section', { class: 'view home' },
      h('div', { class: 'hero' },
        h('span', { class: 'eyebrow', text: 'Tandas con CoDi' }),
        h('h1', null, 'La tanda de siempre, ', h('em', { text: 'sin que nadie guarde el dinero.' })),
        h('p', { class: 'hero__lead', text: 'Cada cuota se paga con CoDi desde tu app del banco y llega directo a la cuenta de quien le toca. Todos ven quién ya pagó.' }),
        h('div', { class: 'hero__ctas' },
          h('a', { class: 'btn btn--primary btn--lg btn--block', href: '#/crear' }, icon('plus'), 'Crear una tanda'),
          h('a', { class: 'btn btn--lg btn--block', href: '#/abrir' }, icon('door'), 'Abrir mi tanda')),
        heroDemo()),
      h('div', { class: 'stack' },
        h('div', { class: 'card' },
          h('ol', { class: 'steps', 'aria-label': 'Cómo funciona' },
            h('li', { class: 'step' }, h('span', { class: 'step__n', text: '1', 'aria-hidden': 'true' }),
              h('div', null, h('b', { text: 'Arma la tanda y comparte el link' }), h('span', { text: 'Cuota, frecuencia y de 2 a 30 personas.' }))),
            h('li', { class: 'step' }, h('span', { class: 'step__n', text: '2', 'aria-hidden': 'true' }),
              h('div', null, h('b', { text: 'Cada quien paga con su app bancaria' }), h('span', { text: 'Escanea el QR CoDi: el dinero va de tu banco al de quien recibe.' }))),
            h('li', { class: 'step' }, h('span', { class: 'step__n', text: '3', 'aria-hidden': 'true' }),
              h('div', null, h('b', { text: 'El libro se pone verde solito' }), h('span', { text: 'Con clave de rastreo de cada pago. Sin capturas de pantalla.' }))))),
        safetyCard(false),
        listItems.length ? h('div', { class: 'card' }, h('div', { class: 'card__head' }, h('h2', { text: 'Mis tandas' })), h('ul', { class: 'mylist' }, listItems)) : null));
    return { el, title: 'Tanda Clara' };
  }

  function OpenView() {
    const err = h('p', { class: 'err', id: 'open-err', role: 'alert' });
    const input = h('input', { class: 'input', id: 'open-id', name: 'tanda', autocomplete: 'off', autocapitalize: 'off', spellcheck: 'false', placeholder: 'Pega el link o el código', 'aria-describedby': 'open-hint open-err', required: true });
    const form = h('form', {
      class: 'card form', novalidate: true,
      onsubmit: (e) => {
        e.preventDefault();
        const raw = input.value.trim();
        const m = /#\/t\/([\w-]{1,64})/.exec(raw);
        const id = m ? m[1] : raw;
        if (!validId(id)) {
          err.textContent = 'Eso no parece un link ni un código de tanda. Ejemplo de código: 3f9a1c22e0';
          input.setAttribute('aria-invalid', 'true');
          input.focus();
          return;
        }
        location.hash = `#/t/${encodeURIComponent(id)}`;
      },
    },
    h('div', { class: 'field' },
      h('label', { for: 'open-id', text: 'Link o código de la tanda' }), input,
      h('p', { class: 'hint', id: 'open-hint', text: 'Te lo compartió quien organiza (por WhatsApp, por ejemplo).' }), err),
    h('button', { class: 'btn btn--primary btn--lg btn--block', type: 'submit', text: 'Abrir tanda' }));
    const el = h('section', { class: 'view' }, backLink('#/', 'Inicio'), h('h1', { text: 'Abrir mi tanda' }), form);
    return { el, title: 'Abrir tanda · Tanda Clara' };
  }

  function CreateView() {
    let members = 5;
    const errBox = h('div', { 'aria-live': 'polite' });
    const nameIn = h('input', { class: 'input', id: 'c-name', name: 'name', maxlength: '60', required: true, autocomplete: 'off', placeholder: 'Ej. Tanda de la oficina', 'aria-describedby': 'c-name-err' });
    const amountIn = h('input', { class: 'input', id: 'c-amount', name: 'amount', type: 'number', inputmode: 'decimal', min: '0.01', max: '50000', step: '0.01', required: true, placeholder: '500', 'aria-describedby': 'c-amount-err' });
    const membersIn = h('input', { class: 'input num', id: 'c-members', name: 'members', type: 'number', inputmode: 'numeric', min: '2', max: '30', value: String(members), 'aria-describedby': 'c-members-hint' });
    const nameErr = h('p', { class: 'err', id: 'c-name-err' });
    const amountErr = h('p', { class: 'err', id: 'c-amount-err' });
    const previewTxt = h('span');
    const previewAmt = h('b', { class: 'money' });
    const preview = h('div', { class: 'preview', 'aria-live': 'polite' }, previewTxt, previewAmt);
    const freqName = 'c-freq';

    function update() {
      const amt = Number(amountIn.value) || 0;
      members = Math.min(30, Math.max(2, Number(membersIn.value) || 2));
      const f = (form.querySelector(`input[name="${freqName}"]:checked`) || {}).value || 'weekly';
      previewTxt.textContent = `Cada ${f === 'weekly' ? 'semana' : f === 'biweekly' ? 'quincena' : 'mes'} alguien recibe`;
      previewAmt.textContent = money(amt * (members - 1));
    }
    const step = (d) => () => { membersIn.value = String(Math.min(30, Math.max(2, (Number(membersIn.value) || 2) + d))); update(); };

    const seg = h('div', { class: 'seg', role: 'radiogroup', 'aria-labelledby': 'c-freq-l' },
      ['weekly', 'biweekly', 'monthly'].map((f, i) => h('label', null,
        h('input', { type: 'radio', name: freqName, value: f, checked: i === 0, onchange: update }), h('span', { text: FREQ[f] }))));

    const submit = h('button', { class: 'btn btn--primary btn--lg btn--block', type: 'submit', text: 'Crear tanda' });
    const form = h('form', { class: 'card form', novalidate: true, onsubmit: onSubmit, oninput: update },
      h('div', { class: 'field' }, h('label', { for: 'c-name', text: 'Nombre de la tanda' }), nameIn, nameErr),
      h('div', { class: 'field' }, h('label', { for: 'c-amount', text: 'Cuota por persona, en pesos' }),
        h('div', { class: 'input-wrap' }, h('span', { class: 'prefix', 'aria-hidden': 'true', text: '$' }), amountIn), amountErr),
      h('fieldset', null, h('legend', { class: 'legend', id: 'c-freq-l', text: '¿Cada cuánto se paga?' }), seg),
      h('div', { class: 'field' }, h('label', { for: 'c-members', text: 'Número de integrantes' }),
        h('div', { class: 'stepper' },
          h('button', { type: 'button', 'aria-label': 'Una persona menos', onclick: step(-1), text: '−' }), membersIn,
          h('button', { type: 'button', 'aria-label': 'Una persona más', onclick: step(1), text: '+' })),
        h('p', { class: 'hint', id: 'c-members-hint', text: 'De 2 a 30. Hay tantas rondas como integrantes: a cada quien le toca recibir una vez.' })),
      notice('info', 'Cada cuota llega directo a la CLABE de quien recibe',
        'Nadie toca el dinero: cada pago CoDi deposita en la cuenta de quien le toca esa ronda. Cada integrante registra su CLABE (activarla puede tardar hasta 5 días hábiles).'),
      preview, errBox, submit);

    async function onSubmit(e) {
      e.preventDefault();
      errBox.replaceChildren();
      let ok = true;
      const name = cleanText(nameIn.value), amount = Number(amountIn.value);
      nameErr.textContent = ''; amountErr.textContent = '';
      nameIn.removeAttribute('aria-invalid'); amountIn.removeAttribute('aria-invalid');
      const nameMsg = tandaNameError(name);
      if (nameMsg) { nameErr.textContent = nameMsg; nameIn.setAttribute('aria-invalid', 'true'); ok = false; }
      if (!(amount >= 0.01 && amount <= 50000) || Math.abs(Math.round(amount * 100) - amount * 100) > 1e-6) { amountErr.textContent = 'Escribe una cuota de $0.01 a $50,000 (máximo 2 decimales).'; amountIn.setAttribute('aria-invalid', 'true'); ok = false; }
      if (!ok) { (nameErr.textContent ? nameIn : amountIn).focus(); return; }
      const body = {
        name, contributionMxn: amount, maxMembers: members,
        frequency: form.querySelector(`input[name="${freqName}"]:checked`).value,
        mode: 'direct', // único modo: no concentramos pagos de terceros
      };
      submit.disabled = true; submit.textContent = 'Creando…';
      try {
        const res = await api('/tandas', { method: 'POST', body });
        const st = loadStore();
        st.created[res.id] = { at: Date.now() };
        st.seen[res.id] = { name, at: Date.now() };
        saveStore(st);
        announce('Tanda creada. Ahora únete como organizador.');
        location.hash = `#/t/${encodeURIComponent(res.id)}/unirme?org=1`;
      } catch (err) {
        errBox.replaceChildren(errorBox(err));
        submit.disabled = false; submit.textContent = 'Crear tanda';
      }
    }
    update();
    const el = h('section', { class: 'view' }, backLink('#/', 'Inicio'),
      flowSteps(1),
      h('div', { class: 'stack' }, h('h1', { text: 'Crea tu tanda' }),
        h('p', { class: 'muted', text: 'Solo 4 datos. Luego te unes tú y compartes el link con tu grupo por WhatsApp.' })), form);
    return { el, title: 'Crear tanda · Tanda Clara' };
  }

  function JoinView(tid, q) {
    const wrap = h('section', { class: 'view' }, skeletonLedger());
    const asOrg = q.get('org') === '1' && !!loadStore().created[tid];
    let destroyed = false;

    (async () => {
      if (getMe(tid)) { location.replace(`#/t/${encodeURIComponent(tid)}`); return; }
      let data;
      try { data = await api(`/tandas/${encodeURIComponent(tid)}`); } catch (err) {
        if (destroyed) return;
        wrap.replaceChildren(err.code === 'tanda_not_found'
          ? emptyState('No encontramos esa tanda', ERRORS.tanda_not_found, h('a', { class: 'btn btn--primary', href: '#/abrir', text: 'Intentar con otro link' }))
          : h('div', { class: 'stack' }, errorBox(err), h('button', { class: 'btn', onclick: () => route(), text: 'Reintentar' })));
        return;
      }
      if (destroyed) return;
      markSeen(tid, data.tanda && data.tanda.name);
      render(data);
    })();

    function render(data) {
      const t = data.tanda || {};
      const taken = new Set((data.members || []).map((m) => m.slot));
      let nextSlot = 1;
      while (taken.has(nextSlot)) nextSlot++;
      if (t.status !== 'open' || taken.size >= t.maxMembers) {
        wrap.replaceChildren(backLink(`#/t/${encodeURIComponent(tid)}`, 'Ver la tanda'),
          emptyState('Esta tanda ya no acepta integrantes', t.status !== 'open' ? ERRORS.tanda_not_open : ERRORS.tanda_full,
            h('a', { class: 'btn btn--primary', href: `#/t/${encodeURIComponent(tid)}`, text: 'Ver el libro público' })));
        return;
      }
      const direct = true; // todas las tandas cobran directo a la CLABE de quien recibe
      const errBox = h('div', { 'aria-live': 'polite' });
      const nameIn = h('input', { class: 'input', id: 'j-name', autocomplete: 'name', maxlength: '60', required: true, placeholder: 'Ej. Ana Gómez', 'aria-describedby': 'j-name-hint j-name-err' });
      const phoneIn = h('input', { class: 'input input--mono', id: 'j-phone', type: 'tel', inputmode: 'numeric', autocomplete: 'tel-national', maxlength: '20', required: true, placeholder: '55 1234 5678', 'aria-describedby': 'j-phone-hint j-phone-err' });
      const clabeIn = h('input', { class: 'input input--mono', id: 'j-clabe', inputmode: 'numeric', autocomplete: 'off', maxlength: '30', required: direct, placeholder: '18 dígitos', 'aria-describedby': 'j-clabe-hint j-clabe-err' });
      const consentIn = h('input', { type: 'checkbox', id: 'j-consent', required: true, 'aria-describedby': 'j-consent-err' });
      const nameErr = h('p', { class: 'err', id: 'j-name-err' }), phoneErr = h('p', { class: 'err', id: 'j-phone-err' });
      const clabeErr = h('p', { class: 'err', id: 'j-clabe-err' }), consentErr = h('p', { class: 'err', id: 'j-consent-err' });
      const clabeOk = h('p', { class: 'ok', 'aria-live': 'polite' });
      const consentBox = h('label', { class: 'consent', for: 'j-consent' }, consentIn,
        h('span', null, h('b', { text: 'Acepto el aviso de privacidad y las reglas de la tanda' }),
          h('ul', null,
            h('li', { text: 'Mi nombre, celular y CLABE se usan solo para generar mis cobros CoDi, enviarme recordatorios y depositarme cuando me toque.' }),
            h('li', { text: 'Mi CLABE se registra con Pey (proveedor CoDi) y Tanda Clara solo guarda sus últimos 4 dígitos.' }),
            h('li', { text: 'En el libro público solo aparece mi nombre abreviado: nunca mi celular ni mi CLABE.' }),
            h('li', { text: 'Tanda Clara no guarda ni custodia dinero: cada pago va de banco a banco por CoDi.' }),
            h('li', { text: 'Me comprometo a pagar mi cuota en cada ronda; mis pagos y su puntualidad quedan en el libro.' }))));

      function checkClabe(final) {
        const c = digits(clabeIn.value);
        clabeOk.textContent = '';
        clabeErr.textContent = '';
        clabeIn.removeAttribute('aria-invalid');
        if (!c) { if (final && direct) { clabeErr.textContent = 'Escribe tu CLABE: ahí recibirás tu ronda.'; clabeIn.setAttribute('aria-invalid', 'true'); return false; } return true; }
        if (c.length < 18) { if (final) { clabeErr.textContent = `Faltan ${18 - c.length} dígitos (son 18).`; clabeIn.setAttribute('aria-invalid', 'true'); return false; } return true; }
        if (c.length > 18 || !isValidClabe(c)) { clabeErr.textContent = 'Esta CLABE no es válida: revisa los dígitos (el último es de verificación).'; clabeIn.setAttribute('aria-invalid', 'true'); return false; }
        const bank = BANKS[c.slice(0, 3)];
        clabeOk.textContent = bank ? `CLABE válida · ${bank}` : 'CLABE válida';
        return true;
      }
      clabeIn.addEventListener('input', () => checkClabe(false));
      phoneIn.addEventListener('input', () => { phoneErr.textContent = ''; phoneIn.removeAttribute('aria-invalid'); });
      consentIn.addEventListener('change', () => { consentErr.textContent = ''; consentBox.removeAttribute('data-invalid'); });

      const submit = h('button', { class: 'btn btn--primary btn--lg btn--block', type: 'submit', text: asOrg ? 'Unirme y organizar' : 'Unirme a la tanda' });
      const form = h('form', { class: 'card form', novalidate: true, onsubmit: onSubmit },
        h('div', { class: 'field' }, h('label', { for: 'j-name', text: 'Tu nombre' }), nameIn,
          h('p', { class: 'hint', id: 'j-name-hint', text: 'En el libro se verá abreviado, por ejemplo "Ana G."' }), nameErr),
        h('div', { class: 'field' }, h('label', { for: 'j-phone', text: 'Tu celular (10 dígitos)' }), phoneIn,
          h('p', { class: 'hint', id: 'j-phone-hint', text: 'Para mandarte el recordatorio de cobro CoDi. No se muestra a nadie.' }), phoneErr),
        h('div', { class: 'field' }, h('label', { for: 'j-clabe', text: direct ? 'Tu CLABE (donde recibirás tu ronda)' : 'Tu CLABE (opcional)' }), clabeIn,
          h('p', { class: 'hint', id: 'j-clabe-hint', text: 'La encuentras en tu app bancaria. Tu banco debe operar CoDi. No se muestra a nadie.' }), clabeOk, clabeErr),
        consentBox, consentErr, errBox, submit);

      async function onSubmit(e) {
        e.preventDefault();
        errBox.replaceChildren();
        // Acepta "+52 55…", "+52 1 55…" (formato viejo de celulares) y CLABEs pegadas con espacios o guiones.
        const name = cleanText(nameIn.value), phone = digits(phoneIn.value).replace(/^521?(?=\d{10}$)/, ''), clabe = digits(clabeIn.value);
        let first = null;
        nameErr.textContent = ''; nameIn.removeAttribute('aria-invalid');
        const nameMsg = personNameError(name);
        if (nameMsg) { nameErr.textContent = nameMsg; nameIn.setAttribute('aria-invalid', 'true'); first = first || nameIn; }
        if (phone.length !== 10) { phoneErr.textContent = 'El celular debe tener 10 dígitos, sin lada internacional.'; phoneIn.setAttribute('aria-invalid', 'true'); first = first || phoneIn; }
        if (!checkClabe(true)) first = first || clabeIn;
        if (!consentIn.checked) { consentErr.textContent = 'Para unirte necesitas marcar la casilla de aceptación.'; consentBox.setAttribute('data-invalid', 'true'); first = first || consentIn; }
        if (first) { first.focus(); announce('Revisa los campos marcados.', true); return; }
        submit.disabled = true; submit.textContent = 'Uniéndote…';
        try {
          const body = { name, phone, consent: true };
          if (clabe) body.clabe = clabe;
          const res = await api(`/tandas/${encodeURIComponent(tid)}/members`, { method: 'POST', body });
          setMe(tid, Object.assign({
            memberId: res.memberId, token: res.memberToken, slot: res.slot, name,
            clabeLast4: clabe ? clabe.slice(-4) : '', bankStatus: res.bankStatus || null,
            isOrganizer: asOrg, tandaName: t.name, joinedAt: Date.now(),
          }, tokenTimes(res)));
          sessionStorage.setItem('tc:justJoined', tid);
          location.hash = `#/t/${encodeURIComponent(tid)}`;
        } catch (err) {
          errBox.replaceChildren(errorBox(err));
          submit.disabled = false; submit.textContent = asOrg ? 'Unirme y organizar' : 'Unirme a la tanda';
          if (err.code === 'bad_clabe') clabeIn.focus();
          else if (err.code === 'bad_phone') phoneIn.focus();
          else if (err.code === 'bad_name') { nameIn.setAttribute('aria-invalid', 'true'); nameIn.focus(); }
        }
      }

      wrap.replaceChildren(
        backLink(`#/t/${encodeURIComponent(tid)}`, 'Ver la tanda'),
        asOrg ? flowSteps(2) : h('span', { hidden: true }),
        h('div', { class: 'stack' },
          asOrg ? null : h('span', { class: 'eyebrow', text: 'Te invitaron' }),
          h('h1', { text: asOrg ? 'Ahora únete tú primero' : `Únete a "${t.name}"` }),
          h('p', { class: 'muted', text: asOrg ? 'Quien crea la tanda organiza y ocupa el lugar #1: recibe en la primera ronda.' : 'Revisa los datos de la tanda antes de unirte.' })),
        h('div', { class: 'card card--tint' },
          h('div', { class: 'tcard__meta' },
            h('span', null, 'Cuota ', h('b', { class: 'money', text: money(t.contributionMxn) })),
            h('span', null, h('b', { text: freqLabel(t.frequency) })),
            h('span', null, h('b', { text: `${taken.size}/${t.maxMembers}` }), ' lugares'),
            h('span', null, 'Tu lugar: ', h('b', { text: `#${nextSlot}` }))),
          h('div', { class: 'deal' },
            h('div', null, h('span', { text: 'Pagas' }), h('b', { class: 'money', text: money(t.contributionMxn) }), h('small', { text: FREQ_UNIT[t.frequency] || '' })),
            h('span', { class: 'deal__arrow', 'aria-hidden': 'true', text: '→' }),
            h('div', null, h('span', { text: 'Recibes en tu turno' }), h('b', { class: 'money', text: money(t.contributionMxn * (t.maxMembers - 1)) }), h('small', { text: 'directo en tu CLABE' })))),
        form,
        safetyCard(true));
      if (!IS_PHONE) nameIn.focus();
    }

    return { el: wrap, title: 'Unirme · Tanda Clara', destroy() { destroyed = true; } };
  }

  // ----------------------------------------------------------------------- Libro público
  function LedgerView(tid) {
    const wrap = h('section', { class: 'view view--wide' }, skeletonLedger());
    const action = h('div', { class: 'actionbar' });
    let data = null, json = '', destroyed = false, poll = null, loaded = false;
    const openDetails = new Set();
    let prevStatus = null; // `${round}:${slot}` -> status
    let prevRoundStatus = null;

    async function load(first) {
      let d;
      if (first) ensureFreshToken(tid);
      try {
        d = await api(`/tandas/${encodeURIComponent(tid)}`);
      } catch (err) {
        if (destroyed) return;
        if (first && !loaded) {
          wrap.replaceChildren(err.code === 'tanda_not_found'
            ? emptyState('No encontramos esa tanda', ERRORS.tanda_not_found, h('div', { class: 'row' }, h('a', { class: 'btn btn--primary', href: '#/abrir', text: 'Abrir otra tanda' }), h('a', { class: 'btn', href: '#/', text: 'Inicio' })))
            : h('div', { class: 'view' }, errorBox(err), h('button', { class: 'btn btn--primary', onclick: () => load(true), text: 'Reintentar' })));
          if (!['tanda_not_found'].includes(err.code)) poll = poll || poller(() => load(true), POLL_MS, POLL_MAX_MS);
        }
        throw err;
      }
      if (destroyed) return;
      loaded = true;
      const nj = JSON.stringify(d);
      if (nj === json) return;
      const changes = diff(d);
      json = nj; data = d;
      markSeen(tid, d.tanda && d.tanda.name);
      render(changes);
      if (first && !poll) poll = poller(() => load(false), POLL_MS, POLL_MAX_MS);
    }

    function diff(d) {
      const flash = new Set();
      const msgs = [];
      const cur = {};
      (d.rounds || []).forEach((r) => (r.contributions || []).forEach((c) => { cur[`${r.round}:${c.slot}`] = c.status; }));
      const rs = {};
      (d.rounds || []).forEach((r) => { rs[r.round] = r.status; });
      if (prevStatus) {
        const me = getMe(tid);
        (d.rounds || []).forEach((r) => (r.contributions || []).forEach((c) => {
          const k = `${r.round}:${c.slot}`;
          if (c.status === 'paid' && prevStatus[k] && prevStatus[k] !== 'paid') {
            flash.add(k);
            msgs.push(me && me.slot === c.slot ? `Tu pago de la ronda ${r.round} quedó registrado.` : `${c.name} pagó su cuota de la ronda ${r.round}.`);
          }
        }));
        (d.rounds || []).forEach((r) => {
          const before = prevRoundStatus[r.round];
          if (before && before !== r.status) {
            if (r.status === 'funded') msgs.push(`¡Ronda ${r.round} fondeada! Ya llegaron todas las cuotas para ${r.recipient.name}.`);
            if (r.status === 'collecting') msgs.push(`Empezó la ronda ${r.round}: ahora recibe ${r.recipient.name}.`);
            if (r.status === 'disputed') msgs.push(`La ronda ${r.round} quedó en disputa.`);
          }
        });
      }
      prevStatus = cur;
      prevRoundStatus = rs;
      if (msgs.length) {
        // Los nombres públicos ya terminan en punto ("Ana G."): evita "Ana G.." al cerrar la frase.
        for (let i = 0; i < msgs.length; i++) msgs[i] = msgs[i].replace(/\.\.$/, '.');
        announce(msgs.join(' '));
        // Aviso visible (aria-hidden: ya se anunció arriba) para que todos los celulares vean el pago llegar.
        const box = $('#toasts');
        msgs.slice(-2).forEach((m) => {
          const tt = h('div', { class: 'toast toast--ok' }, icon(m.includes('fondeada') ? 'gift' : 'check'), h('span', { text: m }));
          box.appendChild(tt);
          setTimeout(() => tt.remove(), 4800);
        });
        if (msgs.some((m) => m.includes('fondeada') || m.startsWith('Tu pago'))) confetti();
      }
      return { flash };
    }

    function render(changes) {
      const me = getMe(tid);
      const t = data.tanda || {};
      const rounds = (data.rounds || []).slice().sort((a, b) => a.round - b.round);
      const cur = rounds.find((r) => r.round === t.currentRound);
      const fk = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.fk : null;

      // --- Tarjeta principal
      const head = h('div', { class: 'card tcard' },
        h('div', { class: 'tcard__top' },
          h('div', { class: 'row' }, chip(tandaState(t)), h('span', { class: 'chip chip--neutral', text: 'Directo a CLABE' })),
          h('h1', { text: t.name || 'Tanda' }),
          h('div', { class: 'tcard__meta' },
            h('span', null, h('b', { class: 'money', text: money(t.contributionMxn) }), ' por persona'),
            h('span', null, h('b', { text: freqLabel(t.frequency) })),
            h('span', null, h('b', { text: String(t.maxMembers) }), ' integrantes'))),
        h('div', { class: 'tcard__body' }, tandaRing(data), whoBlock(t, cur, rounds)));

      const main = [head];
      const side = [];
      if (me && me.isOrganizer && t.status === 'open') main.unshift(flowSteps(3));
      if (me && !me.name) { // entró con su link personal: el link no trae el nombre, tómalo del libro público
        const mine = (data.members || []).find((x) => me.slot && x.slot === me.slot);
        if (mine && mine.name) { me.name = mine.name; setMe(tid, { name: mine.name }); }
      }
      if (me) side.push(meCard(me, t));

      if (t.status === 'open') main.push(openPanel(t, me));
      if (cur && t.status === 'active') main.push(roundCard(cur, t, me, changes.flash));
      if (t.status === 'active' || t.status === 'completed') main.push(turnsCard(rounds, t, me));
      if (t.status === 'completed') main.push(h('div', { class: 'card' }, notice('ok', '¡Tanda completa!', 'Todas las rondas se entregaron. Gracias por cumplir.')));

      const hist = rounds.filter((r) => r.status === 'closed' || (r.status === 'disputed' && r !== cur));
      if (hist.length) main.push(historyCard(hist, t, me));
      if (t.status !== 'open') side.push(membersCard(data, me, t));
      side.push(activityCard());
      side.push(safetyCard(true));

      const mainCol = h('div', { class: 'ledger__main' }, main);
      const sideCol = h('div', { class: 'ledger__side' }, action, side);
      renderAction(t, cur, me);
      wrap.replaceChildren(h('div', { class: 'ledger' }, mainCol, sideCol));
      if (fk) { const again = wrap.querySelector(`[data-fk="${fk}"]`); if (again) again.focus(); }
      loadEvents();

      if (sessionStorage.getItem('tc:justJoined') === tid) {
        sessionStorage.removeItem('tc:justJoined');
        toast(`¡Listo! Ocupas el lugar #${me ? me.slot : ''}. Comparte el link con tu grupo.`, 'ok');
      }
    }

    function whoBlock(t, cur, rounds) {
      if (t.status === 'open') {
        const free = t.maxMembers - (data.members || []).length;
        return h('div', { class: 'who' }, h('span', { class: 'who__label', text: 'Faltan' }),
          h('span', { class: 'who__name', text: free === 1 ? '1 integrante' : `${free} integrantes` }),
          h('span', { class: 'who__sub', text: 'Cuando se llene, quien organiza la inicia.' }));
      }
      if (t.status === 'completed') {
        return h('div', { class: 'who' }, h('span', { class: 'who__label', text: 'Resultado' }),
          h('span', { class: 'who__name', text: `${rounds.length} rondas entregadas` }),
          h('span', { class: 'who__sub', text: 'Todo quedó registrado en el libro.' }));
      }
      if (!cur) return h('div');
      return h('div', { class: 'who' }, h('span', { class: 'who__label', text: `Ronda ${cur.round} · recibe` }),
        h('span', { class: 'who__name', text: `#${cur.recipient.slot} ${cur.recipient.name}` }),
        h('span', { class: 'who__sub', text: `${money(potOf(cur, t))} · ${cur.status === 'collecting' && dueText(cur) ? lcFirst(dueText(cur)) : `vence ${fmtDay(cur.dueDate)}`}` }),
        h('span', { class: 'row', style: { gap: '6px' } }, chip(roundState(cur)), cur.status === 'collecting' ? dueBadge(cur) : null));
    }

    function meCard(me, t) {
      const parts = [`Lugar #${me.slot}`];
      if (me.clabeLast4) parts.push(`CLABE ••• ${me.clabeLast4}`);
      if (me.isOrganizer) parts.push('Organizas');
      const canSave = validId(me.memberId) && typeof me.token === 'string' && me.token.length > 8 && t.status !== 'completed' && t.status !== 'cancelled';
      return h('div', { class: 'card me' },
        h('span', { class: 'avatar', 'aria-hidden': 'true', text: initials(me.name) }),
        h('div', null, h('b', { text: `Tú: ${me.name || ''}` }), h('div', { class: 'small muted', text: parts.join(' · ') }),
          me.bankStatus && me.bankStatus !== 'ACTIVE' && t.status === 'open'
            ? h('div', { class: 'small', style: { color: 'var(--amber)' }, text: 'Tu CLABE se está activando en CoDi.' }) : null),
        canSave ? h('div', { class: 'me__link' },
          h('button', { class: 'btn btn--sm btn--block', type: 'button', 'data-fk': 'my-link', onclick: () => saveMyLink() },
            icon('lock'), 'Guarda tu link personal'),
          h('p', { class: 'small muted', text: 'Ábrelo si cambias de celular o de navegador. No lo reenvíes: con este link se paga a tu nombre.' })) : null);
    }

    // Link personal = el mismo formato que lee AccessView (#/t/{tid}/acceso?m=&k=&s=&e=), armado con lo guardado aquí.
    // El token va en el #hash: no viaja al servidor ni queda en sus logs.
    function personalLink(me) {
      const q = new URLSearchParams({ m: me.memberId, k: me.token, s: String(me.slot || ''), e: String(me.tokenExpiresAt || '') });
      return `${location.origin}${location.pathname}${location.search}#/t/${encodeURIComponent(tid)}/acceso?${q}`;
    }
    async function saveMyLink() {
      const me = getMe(tid);
      if (!me || !me.token) return;
      const link = personalLink(me);
      if (navigator.share) {
        try {
          await navigator.share({ title: 'Mi acceso a la tanda', text: `Mi acceso personal a la tanda (lugar #${me.slot}). No lo reenvíes: con este link se paga a mi nombre.`, url: link });
          return;
        } catch (e) { if (e && e.name === 'AbortError') return; }
      }
      copyText(link, 'Link personal copiado. Guárdalo en un lugar privado; no lo reenvíes.');
    }

    function openPanel(t, me) {
      const members = (data.members || []).slice().sort((a, b) => a.slot - b.slot);
      const bySlot = {};
      members.forEach((m) => { bySlot[m.slot] = m; });
      const slots = [];
      for (let i = 1; i <= t.maxMembers; i++) {
        const m = bySlot[i];
        if (m) {
          const acct = m.accountStatus === 'ACTIVE' ? 'CLABE activa' : m.accountStatus === 'ERROR' ? 'CLABE con error' : 'CLABE en activación';
          slots.push(h('div', { class: 'slot' }, h('span', { class: 'avatar', 'aria-hidden': 'true', text: String(i) }),
            h('span', null, h('b', { text: m.name + (me && me.slot === i ? ' (tú)' : '') }), acct ? h('small', { text: acct }) : null)));
        } else {
          slots.push(h('div', { class: 'slot slot--free' }, h('span', { class: 'avatar', 'aria-hidden': 'true', text: String(i) }), h('span', null, h('b', { text: 'Lugar libre' }))));
        }
      }
      const full = members.length >= t.maxMembers;
      const link = shareLink(tid);
      const linkIn = h('input', { class: 'input', id: 'share-link', readonly: true, value: link, 'aria-label': 'Link para invitar', onfocus: (e) => e.target.select() });
      const shareBtn = h('button', {
        class: 'btn btn--sm', type: 'button', 'data-fk': 'share',
        onclick: async () => {
          if (navigator.share) {
            // El mensaje ya trae el link al final: no se pasa `url` aparte para que no salga duplicado.
            try { await navigator.share({ title: t.name, text: inviteMessage(tid, t) }); return; } catch (e) { if (e && e.name === 'AbortError') return; }
          }
          copyText(link, 'Link copiado. Pégalo en tu grupo.');
        },
      }, icon(navigator.share ? 'share' : 'copy'), navigator.share ? 'Compartir' : 'Copiar');

      const blocks = [
        h('div', { class: 'card__head' }, h('h2', { text: 'Integrantes' }), h('span', { class: 'chip chip--open', text: `${members.length}/${t.maxMembers}` })),
        h('div', { class: 'slots' }, slots),
      ];
      if (!full) {
        blocks.push(h('div', { class: 'stack', style: { 'margin-top': '18px' } },
          h('button', { class: 'btn btn--wa btn--lg btn--block', type: 'button', 'data-fk': 'invite-wa', onclick: () => shareToWhatsApp(inviteMessage(tid, t)) }, icon('chat'), 'Invitar por WhatsApp'),
          h('div', { class: 'field' }, h('label', { for: 'share-link', class: 'small muted', text: 'O copia el link de invitación' }), h('div', { class: 'share' }, linkIn, shareBtn))));
      } else if (t.status === 'open') {
        blocks.push(h('div', { style: { 'margin-top': '14px' } }, notice('ok', '¡Ya están completos!', me && me.isOrganizer ? 'Ya puedes iniciar la tanda: se abre la ronda 1.' : 'Quien organiza ya puede iniciar la tanda.')));
      }
      if (me && me.isOrganizer) {
        const pending = members.filter((m) => m.accountStatus !== 'ACTIVE');
        if (full && pending.length) blocks.push(h('div', { style: { 'margin-top': '14px' } }, notice('warn', 'CLABEs en activación', `${pending.length === 1 ? 'Falta 1 CLABE' : `Faltan ${pending.length} CLABEs`} por activarse en CoDi (hasta 5 días hábiles). Puedes iniciar ya: cada ronda se cobra cuando la CLABE de quien recibe esté activa.`)));
      }
      return h('div', { class: 'card' }, blocks);
    }

    function roundCard(r, t, me, flash) {
      const pot = potOf(r, t), got = Number(r.collectedMxn) || 0;
      const contribs = (r.contributions || []).slice().sort((a, b) => a.slot - b.slot);
      const paidN = contribs.filter((c) => c.status === 'paid').length;
      const pct = pot > 0 ? Math.min(100, Math.round((got / pot) * 100)) : 0;
      const fill = h('div', { class: 'bar__fill' });
      requestAnimationFrame(() => { fill.style.width = pct + '%'; });
      const missing = contribs.filter((c) => c.status !== 'paid');
      let summary;
      if (!missing.length) summary = h('p', { class: 'roundsum roundsum--ok' }, icon('check'), r.status === 'closed' ? 'Ronda entregada.' : `¡Ya pagaron todos! ${r.recipient.name} recibe ${money(got || pot)}.`);
      else summary = h('p', { class: 'roundsum' }, h('b', { text: missing.length === 1 ? 'Falta: ' : `Faltan ${missing.length}: ` }), missing.map((c) => c.name).join(', '));
      return h('div', { class: `card roundcard${r.status === 'funded' ? ' roundcard--funded' : ''}` },
        h('div', { class: 'card__head' }, h('h2', { text: `Cuotas de la ronda ${r.round}` }), chip(roundState(r))),
        h('div', { class: 'progress' },
          h('div', { class: `bar${r.status === 'funded' ? ' bar--funded' : ''}`, role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(pct), 'aria-label': `Recaudado ${money(got)} de ${money(pot)}` }, fill),
          h('div', { class: 'progress__nums' },
            h('span', null, h('b', { class: 'money', text: money(got) }), ` de ${money(pot)}`),
            h('span', { text: `${paidN} de ${contribs.length} pagaron` }))),
        h('div', { 'aria-live': 'polite' }, summary),
        r.status === 'disputed' ? h('div', { style: { 'margin-top': '12px' } }, notice('warn', 'Ronda en disputa', 'Quien recibe reportó un problema. Platíquenlo en el grupo; los pagos y sus claves de rastreo quedan aquí como evidencia.')) : null,
        h('ul', { class: 'list', style: { 'margin-top': '10px' }, 'aria-label': `Cuotas de la ronda ${r.round}` },
          contribs.map((c) => contribItem(c, r, me, flash.has(`${r.round}:${c.slot}`)))),
        h('p', { class: 'small muted', style: { 'margin-top': '10px' }, text: `#${r.recipient.slot} ${r.recipient.name} recibe esta ronda y no paga cuota.` }),
        r.status === 'collecting' && me && contribs.some((c) => c.slot === me.slot && c.status !== 'paid')
          ? h('p', { class: 'small muted remindline' }, icon('phone'), REMINDER_NOTE) : null,
        r.status === 'collecting' && paidN < contribs.length
          ? h('button', { class: 'btn btn--wa btn--block', type: 'button', 'data-fk': 'who-missing', style: { 'margin-top': '12px' }, onclick: () => shareToWhatsApp(missingMessage(tid, t, r)) },
            icon('chat'), '¿Quién falta? Avisar al grupo')
          : null);
    }

    // Calendario de turnos: quién recibe cada ronda, cuándo, y quién sigue.
    function turnsCard(rounds, t, me) {
      const curN = t.currentRound;
      const items = rounds.map((r) => {
        let st, label;
        if (r.status === 'closed') { st = 'done'; label = 'Entregada'; }
        else if (r.round === curN && t.status === 'active') { st = 'now'; label = r.status === 'funded' ? 'Lista para entregar' : r.status === 'disputed' ? 'En disputa' : 'Ahora'; }
        else if (r.round === curN + 1) { st = 'next'; label = 'Sigue'; }
        else { st = 'later'; label = ''; }
        const mine = me && r.recipient && me.slot === r.recipient.slot;
        return h('li', { class: `turn turn--${st}${mine ? ' turn--me' : ''}`, 'aria-current': st === 'now' ? 'step' : null },
          h('span', { class: 'turn__dot', 'aria-hidden': 'true' }, st === 'done' ? icon('check') : String(r.round)),
          h('div', { class: 'turn__body' },
            h('b', { text: `${r.recipient ? r.recipient.name : ''}${mine ? ' (tú)' : ''}` }),
            h('span', { class: 'small muted', text: `Ronda ${r.round} · ${fmtDay(r.dueDate)}` })),
          label ? h('span', { class: 'turn__tag', text: label }) : h('span'));
      });
      const myRound = me && rounds.find((r) => r.recipient && r.recipient.slot === me.slot);
      return h('div', { class: 'card' },
        h('div', { class: 'card__head' }, h('h2', { text: 'Turnos' }),
          myRound && myRound.status !== 'closed' ? h('span', { class: 'chip chip--open', text: `Te toca: ${fmtShort(myRound.dueDate)}` }) : null),
        h('ol', { class: 'turns', 'aria-label': 'Orden de quién recibe cada ronda' }, items));
    }

    function historyCard(hist, t, me) {
      return h('div', { class: 'card' },
        h('div', { class: 'card__head' }, h('h2', { text: 'Historial de rondas' })),
        hist.slice().reverse().map((r) => {
          const d = h('details', { class: 'round', open: openDetails.has(r.round) },
            h('summary', null,
              h('span', null, h('b', { text: `Ronda ${r.round} · ${r.recipient.name}` }), h('br'),
                h('span', { class: 'small muted', text: `${money(r.collectedMxn)} · ${fmtDay(r.dueDate)}` })),
              chip(roundState(r))),
            h('ul', { class: 'list' }, (r.contributions || []).map((c) => contribItem(c, r, me, false))));
          d.addEventListener('toggle', () => { if (d.open) openDetails.add(r.round); else openDetails.delete(r.round); });
          return d;
        }));
    }

    function membersCard(d, me, t) {
      const members = (d.members || []).slice().sort((a, b) => a.slot - b.slot);
      return h('div', { class: 'card' },
        h('div', { class: 'card__head' }, h('h2', { text: 'Integrantes' })),
        h('ul', { class: 'list' }, members.map((m) => {
          const ts = m.trustScore;
          const rec = (d.rounds || []).find((r) => r.recipient && r.recipient.slot === m.slot);
          return h('li', { class: `item item--2col${me && me.slot === m.slot ? ' item--me' : ''}` },
            h('span', { class: 'avatar', 'aria-hidden': 'true', text: String(m.slot) }),
            h('div', null, h('div', { class: 'item__name', text: m.name + (me && me.slot === m.slot ? ' (tú)' : '') }),
              h('div', { class: 'item__sub', text: rec ? `Recibe en la ronda ${rec.round} · ${fmtShort(rec.dueDate)}` : '' }),
              h('div', { class: 'row', style: { gap: '4px 12px', 'margin-top': '4px' } },
                ts == null ? h('span', { class: 'chip chip--neutral', text: 'Sin pagos aún' })
                  : h('span', { class: `chip ${ts >= 0.9 ? 'chip--paid' : ts >= 0.6 ? 'chip--pending' : 'chip--late'}`, text: `${Math.round(ts * 100)}% puntual` }),
                me && me.isOrganizer && me.slot !== m.slot
                  ? h('button', { class: 'linkbtn', type: 'button', 'data-fk': `recover-${m.slot}`, 'aria-label': `Reenviar acceso a ${m.name}`, onclick: (e) => recoverAccess(m, e.currentTarget) }, 'Reenviar acceso')
                  : null)));
        })));
    }

    // Quien organiza reemite el acceso de alguien que cambió de celular o lo perdió (hallazgo G-7).
    // El link lleva el token nuevo en el #hash (no viaja al servidor); el anterior deja de servir.
    async function recoverAccess(m, btn) {
      // Diálogo propio: en el navegador interno de WhatsApp los diálogos nativos pueden no aparecer.
      const ok = await confirmDialog({
        title: `¿Reenviar acceso a #${m.slot} ${m.name}?`,
        text: 'Su acceso anterior dejará de funcionar. Mándale el link solo a esa persona: con él se paga a su nombre.',
        okText: 'Reenviar acceso',
      });
      if (!ok || destroyed) return;
      btn.disabled = true;
      try {
        const res = await api(`/tandas/${encodeURIComponent(tid)}/slots/${m.slot}/recover`, { method: 'POST', body: {}, auth: getMe(tid) });
        const q = new URLSearchParams({ m: res.memberId, k: res.memberToken, s: String(res.slot), e: String(res.memberTokenExpiresAt || '') });
        const link = `${location.origin}${location.pathname}${location.search}#/t/${encodeURIComponent(tid)}/acceso?${q}`;
        if (navigator.share) {
          try { await navigator.share({ title: 'Tu acceso a la tanda', text: `Tu acceso a la tanda (lugar #${res.slot}). No lo compartas con nadie más.`, url: link }); return; } catch (e) {
            // Canceló la hoja de compartir: no copiamos a escondidas. Si lo necesita, vuelve a "Reenviar acceso".
            if (e && e.name === 'AbortError') { toast('No se compartió. Si lo necesitas, toca «Reenviar acceso» otra vez.'); return; }
          }
        }
        copyText(link, `Link de acceso copiado. Mándaselo solo a #${res.slot}.`);
      } catch (err) {
        toast(humanError(err).text || 'No se pudo reenviar el acceso.', 'err');
      } finally {
        btn.disabled = false;
      }
    }

    const feedBox = h('ul', { class: 'feed' });
    function activityCard() {
      return h('div', { class: 'card' }, h('div', { class: 'card__head' }, h('h2', { text: 'Actividad' })), feedBox);
    }
    let eventsJson = '';
    async function loadEvents() {
      try {
        const ev = await api(`/tandas/${encodeURIComponent(tid)}/events`);
        const list = Array.isArray(ev) ? ev : Array.isArray(ev.events) ? ev.events : [];
        const nj = JSON.stringify(list.slice(-20));
        if (nj === eventsJson && feedBox.childNodes.length) return;
        eventsJson = nj;
        const items = list.slice().reverse().map(eventItem).filter(Boolean).slice(0, 8);
        feedBox.replaceChildren(...(items.length ? items : [h('li', { text: 'Sin actividad todavía.' })]));
      } catch (_) {
        if (!feedBox.childNodes.length) feedBox.replaceChildren(h('li', { text: 'No pudimos cargar la actividad.' }));
      }
    }
    function eventItem(e) {
      const d = e.data || {};
      const slot = d.slot != null ? `#${d.slot}` : '';
      const map = {
        tanda_created: ['Se creó la tanda', ''],
        member_joined: [`${d.name || 'Alguien'} se unió (lugar ${slot})`, ''],
        tanda_started: ['La tanda arrancó', ''],
        round_opened: [`Abrió la ronda ${d.round}`, ''],
        contribution_paid: [`Pago recibido · ronda ${d.round}`, 'ev-paid'],
        round_funded: [`Ronda ${d.round} fondeada`, 'ev-funded'],
        round_closed: [`Ronda ${d.round} entregada`, 'ev-paid'],
        round_disputed: [`Ronda ${d.round} en disputa`, 'ev-dispute'],
        tanda_completed: ['Tanda completada', 'ev-funded'],
        reminder_sent: [`Recordatorio CoDi al lugar ${slot}`, ''],
        push_sent: [`Solicitud de cobro CoDi al celular del lugar ${slot}`, ''],
        payment_mismatch: [`Pago con monto distinto en la ronda ${d.round}`, 'ev-dispute'],
        bank_account_status: [`CLABE del lugar ${slot}: ${d.status === 'ACTIVE' ? 'activa' : String(d.status || '').toLowerCase()}`, ''],
      };
      const m = map[e.type];
      if (!m) return null;
      return h('li', { class: m[1] || null },
        h('span', null, m[0], e.type === 'contribution_paid' && d.tracking ? h('span', { class: 'line small muted' }, 'Rastreo ', h('span', { class: 'trk', text: String(d.tracking) })) : null),
        h('time', { text: fmtTs(e.ts) }));
    }

    function renderAction(t, cur, me) {
      const items = [];
      const base = `#/t/${encodeURIComponent(tid)}`;
      if (!me) {
        if (t.status === 'open') items.push(h('a', { class: 'btn btn--primary btn--lg btn--block', href: `${base}/unirme`, 'data-fk': 'join' }, icon('plus'), 'Unirme a esta tanda'));
        else {
          items.push(h('p', { class: 'actionbar__note', text: 'Estás viendo el libro público de esta tanda.' }));
          if (t.status === 'active') items.push(h('p', { class: 'actionbar__hint', text: '¿Ya te uniste? Ábrela en el navegador donde te uniste o pide a quien organiza «Reenviar acceso».' }));
        }
      } else if (t.status === 'open') {
        const full = (data.members || []).length >= t.maxMembers;
        if (me.isOrganizer) {
          items.push(h('button', { class: 'btn btn--primary btn--lg btn--block', type: 'button', 'data-fk': 'start', 'aria-disabled': full ? null : 'true', onclick: () => (full ? startTanda() : toast('Aún faltan integrantes: comparte el link.', 'err')) }, icon('play'), 'Iniciar tanda'));
          if (!full) items.push(h('p', { class: 'actionbar__note', text: `Podrás iniciar cuando se unan los ${t.maxMembers} integrantes.` }));
        } else {
          items.push(h('p', { class: 'actionbar__note', text: full ? 'Lista para arrancar. Quien organiza la inicia.' : 'Ya estás dentro. Esperando a que se llene la tanda.' }));
        }
      } else if (t.status === 'active' && cur) {
        const isRecipient = cur.recipient && cur.recipient.slot === me.slot;
        const mine = (cur.contributions || []).find((c) => c.slot === me.slot);
        if (isRecipient) {
          if (cur.status === 'funded') {
            items.push(h('button', { class: 'btn btn--jade btn--lg btn--block', type: 'button', 'data-fk': 'confirm', onclick: () => confirmRound(cur) }, icon('check'), `Recibí ${money(potOf(cur, t))}`));
          } else if (cur.status === 'collecting') {
            items.push(h('p', { class: 'actionbar__note', text: 'Te toca recibir esta ronda. Cuando lleguen todas las cuotas, confirma aquí.' }));
          } else if (cur.status === 'disputed') {
            items.push(h('p', { class: 'actionbar__note', text: 'Reportaste un problema en esta ronda.' }));
          }
          if (cur.status !== 'disputed') items.push(h('button', { class: 'btn btn--danger btn--sm btn--block', type: 'button', 'data-fk': 'dispute', onclick: () => disputeRound(cur) }, icon('flag'), 'Reportar un problema'));
        } else if (mine && mine.status !== 'paid' && cur.status === 'collecting') {
          items.push(h('a', { class: 'btn btn--primary btn--lg btn--block', href: `${base}/pagar/${cur.round}`, 'data-fk': 'pay' }, icon('qr'), `Pagar mi cuota · ${money(t.contributionMxn)}`));
          items.push(h('p', { class: 'actionbar__note', text: `Va directo a ${cur.recipient.name} por CoDi · ${lcFirst(dueText(cur))}` }));
        } else if (mine && mine.status === 'paid') {
          items.push(h('div', { class: 'done-note' }, icon('check'), `Ya pagaste la ronda ${cur.round}`));
        }
      }
      action.replaceChildren(items.length ? h('div', { class: 'actionbar__inner' }, items) : '');
      if (!items.length) action.replaceChildren();
    }

    // Evita dobles envíos (doble tap, o tocar otra vez el botón mientras responde el servidor).
    let busy = false;
    async function once(fn) {
      if (busy) return;
      busy = true;
      try { await fn(); } finally { busy = false; }
    }
    function startTanda() {
      return once(async () => {
        const date = await confirmDialog({ title: 'Iniciar la tanda', text: 'Se fija el orden de los lugares y se abre la ronda 1. Ya no podrán entrar más personas.', okText: 'Iniciar', input: 'date' });
        if (!date || destroyed) return;
        const me = getMe(tid);
        const path = `/tandas/${encodeURIComponent(tid)}/start`;
        try {
          let res;
          try {
            res = await api(path, { method: 'POST', body: { startDate: date }, auth: me });
          } catch (err) {
            if (!err || err.code !== 'accounts_not_active' || destroyed) throw err;
            // Pey tarda hasta 5 días hábiles en activar una CLABE nueva. Diálogo propio (no window.confirm: en el
            // navegador interno de WhatsApp/Instagram los diálogos nativos pueden no aparecer y regresar "cancelar").
            const pend = ((data && data.members) || []).filter((m) => m.accountStatus !== 'ACTIVE').sort((a, b) => a.slot - b.slot);
            const who = pend.length ? ` (${pend.map((m) => `#${m.slot} ${m.name}`).join(', ')})` : '';
            const go = await confirmDialog({
              title: '¿Iniciar con CLABEs en activación?',
              text: `Algunas CLABEs aún se están activando en CoDi${who}; puede tardar hasta 5 días hábiles. Si inicias ya, las cuotas de cada ronda se podrán pagar cuando la CLABE de quien recibe esté activa.`,
              okText: 'Iniciar de todos modos',
            });
            if (!go || destroyed) return;
            res = await api(path, { method: 'POST', body: { startDate: date, allowPendingAccounts: true }, auth: me });
          }
          absorbToken(tid, res);
          toast('¡La tanda arrancó! Ronda 1 abierta.', 'ok');
          confetti();
          await load(false).catch(() => {});
          if (!destroyed) await announceRound1();
        } catch (err) {
          if (err && err.code === 'tanda_not_open') { load(false).catch(() => {}); return; } // ya había arrancado (otra pestaña)
          showErr(err);
        }
      });
    }
    // Recién arrancada: invita a quien organiza a avisar al grupo (mismo mensaje que "¿Quién falta?", ronda 1).
    async function announceRound1() {
      const r1 = data && (data.rounds || []).find((r) => r.round === 1);
      if (!r1 || !data.tanda) return;
      const go = await confirmDialog({
        title: 'Avisa al grupo que ya pueden pagar',
        text: `La ronda 1 está abierta: ${r1.recipient ? `recibe #${r1.recipient.slot} ${r1.recipient.name}` : 'ya se puede pagar'}. Manda al grupo quién paga y el link para pagar con CoDi.`,
        okText: 'Avisar por WhatsApp', okClass: 'btn--wa', okIcon: 'chat', cancelText: 'Ahora no',
      });
      if (go && !destroyed) await shareToWhatsApp(missingMessage(tid, data.tanda, r1));
    }
    function confirmRound(r) { return once(() => confirmRoundInner(r)); }
    async function confirmRoundInner(r) {
      const ok = await confirmDialog({ title: `¿Recibiste ${money(r.collectedMxn)}?`, text: 'Revisa tu app bancaria. Al confirmar se cierra esta ronda y se abre la siguiente.', okText: 'Sí, lo recibí', okClass: 'btn--jade' });
      if (!ok || destroyed) return;
      try {
        const res = await api(`/tandas/${encodeURIComponent(tid)}/rounds/${r.round}/confirm`, { method: 'POST', body: {}, auth: getMe(tid) });
        absorbToken(tid, res);
        toast(`Ronda ${r.round} entregada. ¡Gracias por confirmar!`, 'ok');
        await load(false).catch(() => {});
      } catch (err) {
        if (err && err.code === 'already_confirmed') { load(false).catch(() => {}); return; }
        showErr(err);
      }
    }
    function disputeRound(r) { return once(() => disputeRoundInner(r)); }
    async function disputeRoundInner(r) {
      const note = await confirmDialog({ title: 'Reportar un problema', text: 'La ronda quedará marcada "en disputa" en el libro público para que el grupo lo revise.', okText: 'Enviar reporte', okClass: 'btn--danger', input: 'note' });
      if (note === null || destroyed) return;
      try {
        const res = await api(`/tandas/${encodeURIComponent(tid)}/rounds/${r.round}/dispute`, { method: 'POST', body: { note: String(note).slice(0, 300) }, auth: getMe(tid) });
        absorbToken(tid, res);
        toast('Reporte enviado. La ronda quedó en disputa.', 'ok');
        await load(false).catch(() => {});
      } catch (err) { showErr(err); }
    }
    function showErr(err) {
      const e = humanError(err);
      toast(e.text, 'err');
    }

    load(true).catch(() => {});
    document.body.appendChild(action);
    return {
      el: wrap, title: 'Libro de la tanda · Tanda Clara',
      destroy() { destroyed = true; if (poll) poll.stop(); action.remove(); },
    };
  }

  // ----------------------------------------------------------------------- Pagar
  function PayView(tid, n) {
    const base = `#/t/${encodeURIComponent(tid)}`;
    const me = getMe(tid);
    const wrap = h('section', { class: 'view' });
    let destroyed = false, poll = null, tick = null, pushTick = null, lastLedger = null;
    if (!me) {
      wrap.append(backLink(base, 'Volver al libro'),
        emptyState('Primero únete a la tanda', 'Para pagar una cuota necesitas abrir la tanda desde el celular con el que te uniste.', h('a', { class: 'btn btn--primary', href: base, text: 'Ver la tanda' })));
      return { el: wrap, title: 'Pagar · Tanda Clara' };
    }

    const status = h('div', { class: 'waiting', role: 'status', 'aria-live': 'polite' });
    const qrbox = h('div', { class: 'qrbox' });
    const timer = h('span', { class: 'timer' });
    const body = h('div', { class: 'stack-lg' });
    wrap.append(backLink(base, 'Volver al libro'),
      h('div', { class: 'card pay stack', 'aria-busy': 'true' },
        h('div', { class: 'sk sk-line', style: { width: '40%', margin: '0 auto' } }),
        h('div', { class: 'sk', style: { width: '70%', height: '48px', margin: '0 auto' } }),
        h('div', { class: 'sk', style: { width: 'min(78vw,300px)', 'aspect-ratio': '1', margin: '10px auto', 'border-radius': '22px' } }),
        h('p', { class: 'muted', text: 'Generando tu QR CoDi…' })));

    const cacheKey = `tc:charge:${tid}:${n}:${me.memberId}`;
    function cachedCharge() {
      try {
        const c = JSON.parse(sessionStorage.getItem(cacheKey) || 'null');
        if (c && c.expiresAtMs - Date.now() > 60000) return c;
      } catch (_) { /* nada */ }
      return null;
    }
    function expiryMs(d) {
      const ea = d.expiresAt;
      if (typeof ea === 'number' && ea > 0) return ea < 1e12 ? ea * 1000 : ea;
      if (typeof ea === 'string' && !Number.isNaN(Date.parse(ea))) return Date.parse(ea);
      const secs = Number(d.expiresInSeconds || d.expiration || 3600);
      return Date.now() + secs * 1000;
    }

    async function getCharge(force) {
      const c = !force && cachedCharge();
      if (c) return c;
      await ensureFreshToken(tid);
      const d = await api(`/tandas/${encodeURIComponent(tid)}/rounds/${n}/charge`, { method: 'POST', body: {}, auth: getMe(tid) });
      absorbToken(tid, d);
      d.expiresAtMs = expiryMs(d);
      try {
        // No es secreto: un QR CoDi solo sirve para pagar a quien recibe. Evita crear QRs duplicados al recargar.
        sessionStorage.setItem(cacheKey, JSON.stringify(d));
      } catch (_) { /* cuota de almacenamiento */ }
      return d;
    }

    function qrVisual(d) {
      const img64 = typeof d.qrImage === 'string' ? d.qrImage.trim().replace(/^data:image\/png;base64,/, '') : '';
      const fromString = () => {
        if (d.qrString && window.TandaQR) {
          try {
            const svg = window.TandaQR.toSvg(String(d.qrString), { quiet: 2 });
            svg.setAttribute('role', 'img');
            svg.setAttribute('aria-label', `Código QR CoDi para pagar ${money(d.amountMxn)}`);
            return svg;
          } catch (_) { /* demasiado largo */ }
        }
        return h('div', { class: 'stack' }, notice('warn', 'No pudimos dibujar el QR', 'Copia el código y pégalo en tu app bancaria, o pide el QR a quien organiza.'));
      };
      if (img64 && /^[A-Za-z0-9+/=\s]+$/.test(img64) && img64.length > 64) {
        const img = h('img', { alt: `Código QR CoDi para pagar ${money(d.amountMxn)}`, width: '268', height: '268' });
        img.addEventListener('error', () => img.replaceWith(fromString()), { once: true });
        img.src = `data:image/png;base64,${img64.replace(/\s+/g, '')}`;
        return img;
      }
      return fromString();
    }

    // PNG del QR para "Guardar imagen": el qrImage de Pey si viene; si no, se dibuja el qrString en un canvas.
    function validImg64(d) {
      const img64 = typeof d.qrImage === 'string' ? d.qrImage.trim().replace(/^data:image\/png;base64,/, '').replace(/\s+/g, '') : '';
      return img64 && /^[A-Za-z0-9+/=]+$/.test(img64) && img64.length > 64 ? img64 : '';
    }
    function canvasBlob(cv) {
      return new Promise((resolve, reject) => cv.toBlob((b) => (b ? resolve(b) : reject(new Error('png'))), 'image/png'));
    }
    async function qrPngBlob(d) {
      const img64 = validImg64(d);
      if (img64) {
        try {
          // Se re-dibuja con margen blanco: algunas apps no leen QRs pegados al borde de la imagen.
          const img = new Image();
          img.src = `data:image/png;base64,${img64}`;
          await img.decode();
          const pad = Math.round(Math.max(img.naturalWidth, img.naturalHeight) * 0.08);
          const cv = h('canvas', { width: String(img.naturalWidth + pad * 2), height: String(img.naturalHeight + pad * 2) });
          const ctx = cv.getContext('2d');
          ctx.fillStyle = '#fff';
          ctx.fillRect(0, 0, cv.width, cv.height);
          ctx.imageSmoothingEnabled = false;
          ctx.drawImage(img, pad, pad);
          return await canvasBlob(cv);
        } catch (_) { /* se intenta con el qrString */ }
      }
      if (!d.qrString || !window.TandaQR) throw new Error('sin QR');
      const { size, modules } = window.TandaQR.encode(String(d.qrString));
      const quiet = 4, scale = Math.max(4, Math.floor(720 / (size + quiet * 2)));
      const dim = (size + quiet * 2) * scale;
      const cv = h('canvas', { width: String(dim), height: String(dim) });
      const ctx = cv.getContext('2d');
      ctx.fillStyle = '#fff';
      ctx.fillRect(0, 0, dim, dim);
      ctx.fillStyle = '#000';
      for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) if (modules[y][x]) ctx.fillRect((x + quiet) * scale, (y + quiet) * scale, scale, scale);
      return canvasBlob(cv);
    }
    async function saveQrImage(d, btn) {
      if (btn) btn.disabled = true;
      try {
        const blob = await qrPngBlob(d);
        const fname = `qr-codi-tanda-ronda-${n}.png`;
        let file = null;
        try { file = new File([blob], fname, { type: 'image/png' }); } catch (_) { file = null; }
        if (file && navigator.canShare && navigator.share && navigator.canShare({ files: [file] })) {
          try {
            await navigator.share({ files: [file], title: 'QR CoDi de mi cuota' });
            toast('Listo. Ahora ábrelo desde la app de tu banco (CoDi → pagar desde imagen).', 'ok');
            return;
          } catch (e) { if (e && e.name === 'AbortError') return; }
        }
        const url = URL.createObjectURL(blob);
        const a = h('a', { download: fname });
        a.href = url; // blob: (h() solo acepta # y http/https en href)
        document.body.appendChild(a);
        a.click();
        a.remove();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
        toast('Imagen del QR guardada. Ábrela desde la app de tu banco (CoDi → pagar desde imagen).', 'ok');
      } catch (_) {
        toast('No pudimos guardar la imagen. Toma una captura de pantalla del QR.', 'err');
      } finally {
        if (btn) btn.disabled = false;
      }
    }

    async function start(force) {
      if (poll) poll.stop();
      clearInterval(tick);
      let d;
      try {
        d = await getCharge(force);
      } catch (err) {
        if (destroyed) return;
        if (err.code === 'already_paid') {
          // 409 en charge = la cuota ya está pagada (p.ej. se concilió un QR anterior): se pinta como pagada.
          sessionStorage.removeItem(cacheKey);
          wrap.replaceChildren(backLink(base, 'Volver al libro'),
            h('h1', { class: 'sr-only', text: `Cuota de la ronda ${n} pagada` }),
            h('div', { class: 'card pay stack' },
              h('div', { class: 'qrbox qrbox--paid' }, h('div', { class: 'qrbox__overlay' }, h('div', { class: 'bigcheck' }, icon('check')))),
              h('div', { class: 'waiting waiting--paid', role: 'status' }, icon('check'), 'Pagada ✓'),
              h('p', { class: 'muted', text: 'Tu cuota de esta ronda ya está registrada. No necesitas pagar otra vez.' }),
              h('a', { class: 'btn btn--jade btn--lg btn--block', href: base, text: 'Ver el libro' })));
          return;
        }
        let retryBtn = null;
        if (!['contribution_not_found', 'round_not_collecting', 'not_recipient', 'token_expired', 'unauthorized', 'tanda_not_found'].includes(err.code)) {
          retryBtn = h('button', { class: 'btn btn--primary btn--block', type: 'button', onclick: () => start(true), text: 'Intentar de nuevo' });
          if (err.retryAfter) {
            // Pey sin idempotencia: no reintentamos solos; el botón se habilita al terminar la espera y el usuario decide.
            let left = err.retryAfter;
            retryBtn.disabled = true;
            const paint = () => { retryBtn.textContent = left > 0 ? `Intentar de nuevo en ${left} s` : 'Intentar de nuevo'; retryBtn.disabled = left > 0; };
            paint();
            const iv = setInterval(() => { left--; paint(); if (left <= 0 || destroyed) clearInterval(iv); }, 1000);
          }
        }
        wrap.replaceChildren(backLink(base, 'Volver al libro'), h('h1', { class: 'sr-only', text: 'No se pudo generar el QR' }),
          h('div', { class: 'card stack' }, errorBox(err), retryBtn || h('a', { class: 'btn btn--primary btn--block', href: base, text: 'Ver el libro' })));
        return;
      }
      if (destroyed) return;
      renderCharge(d);
    }

    // "Pagar desde este cel": Pey manda una solicitud de cobro CoDi al celular REGISTRADO (el servidor no acepta otro número).
    const pushMsg = h('div', { class: 'push__msg', 'aria-live': 'polite' });
    const pushBtn = h('button', {
      class: `btn ${IS_PHONE ? 'btn--primary btn--lg' : 'btn--sm'} btn--block`, type: 'button', 'data-fk': 'push', onclick: () => sendPush(),
    }, icon('phone'), 'Pagar desde este cel');
    const pushBox = h('div', { class: `push${IS_PHONE ? ' push--main' : ''}` },
      pushBtn,
      h('p', { class: 'small muted push__hint', text: 'Te llega una solicitud de cobro CoDi a la app de tu banco. No llega en todos los bancos: si no te llega, usa el QR.' }),
      pushMsg);
    async function sendPush() {
      pushBtn.disabled = true;
      pushMsg.replaceChildren(h('p', { class: 'small muted', text: 'Enviando la solicitud a tu celular…' }));
      try {
        await ensureFreshToken(tid);
        const r = await api(`/tandas/${encodeURIComponent(tid)}/rounds/${n}/push`, { method: 'POST', body: {}, auth: getMe(tid) });
        absorbToken(tid, r);
        if (destroyed) return;
        const last4 = String(r.phoneLast4 || '').replace(/\D/g, '').slice(-4);
        pushMsg.replaceChildren(notice('ok', 'Abre la app de tu banco',
          `Te llegó una solicitud de cobro CoDi de ${money(r.amountMxn)} a tu número ••${last4}. Si no te llega en 1 minuto, usa el QR o pídele a alguien que lo escanee.`));
        announce(`Solicitud de cobro enviada a tu número terminado en ${last4}.`);
        collapseQr();
        coolDown(60);
        if (poll) poll.now();
      } catch (err) {
        if (destroyed) return;
        if (err.code === 'already_paid') { if (poll) poll.now(); pushMsg.replaceChildren(errorBox(err)); return; }
        pushMsg.replaceChildren(errorBox(err));
        coolDown(err.retryAfter || 0);
      }
    }
    function coolDown(secs) {
      clearInterval(pushTick);
      let left = Math.max(0, Math.ceil(secs));
      const label = (txt) => pushBtn.replaceChildren(icon('phone'), txt);
      const paint = () => {
        pushBtn.disabled = left > 0;
        label(left > 0 ? `Volver a enviar en ${left} s` : 'Volver a enviar a mi cel');
      };
      paint();
      if (left > 0) pushTick = setInterval(() => { left--; paint(); if (left <= 0 || destroyed) clearInterval(pushTick); }, 1000);
    }

    async function remindGroup(btn) {
      btn.disabled = true;
      try {
        const led = lastLedger || await api(`/tandas/${encodeURIComponent(tid)}`);
        const r = (led.rounds || []).find((x) => x.round === n);
        if (r) await shareToWhatsApp(missingMessage(tid, led.tanda || {}, r));
      } catch (err) {
        toast(humanError(err).text, 'err');
      } finally {
        btn.disabled = false;
      }
    }

    // Tras mandar la solicitud CoDi al celular, el QR se esconde detrás de un botón: así no se paga dos veces.
    const qrSection = h('div', { class: 'qrsec stack', id: 'qr-section' });
    const qrToggle = h('button', {
      class: 'btn btn--ghost btn--sm btn--block qrsec__toggle', type: 'button', hidden: true, 'aria-controls': 'qr-section', 'aria-expanded': 'true',
      onclick: () => {
        const show = qrSection.hidden;
        qrSection.hidden = !show;
        qrToggle.setAttribute('aria-expanded', String(show));
        qrToggle.replaceChildren(icon('qr'), show ? 'Ocultar el QR' : '¿No te llegó? Paga con el QR');
      },
    });
    function collapseQr() {
      qrSection.hidden = true;
      qrToggle.hidden = false;
      qrToggle.setAttribute('aria-expanded', 'false');
      qrToggle.replaceChildren(icon('qr'), '¿No te llegó? Paga con el QR');
    }
    function expandQr() {
      qrSection.hidden = false;
      qrToggle.hidden = true;
    }

    function renderCharge(d) {
      let recipientName = '';
      let roundObj = null;
      qrbox.className = 'qrbox';
      qrbox.replaceChildren(qrVisual(d));
      expandQr();
      setStatus('waiting');
      const qrString = String(d.qrString || '');
      const toLine = h('p', { class: 'pay__to' }, `Ronda ${n} · `, h('span', { text: 'para quien recibe' }));
      const canSave = !!(validImg64(d) || (d.qrString && window.TandaQR));
      const saveBtn = canSave ? h('button', {
        class: `btn ${IS_PHONE ? '' : 'btn--sm '}btn--block`, type: 'button', 'data-fk': 'save-qr',
        onclick: (e) => saveQrImage(d, e.currentTarget),
      }, icon('share'), 'Guardar imagen del QR') : null;
      // En el cel: pagar con el QR desde el MISMO celular = guardar la imagen y abrirla en la app del banco.
      const saveBox = saveBtn && IS_PHONE ? h('div', { class: 'savebox' },
        saveBtn,
        h('ol', { class: 'savebox__steps', 'aria-label': 'Pagar con el QR desde este celular' },
          h('li', { text: 'Guarda la imagen' }), h('li', { text: 'Abre la app de tu banco' }), h('li', { text: 'CoDi' }),
          h('li', { text: 'Pagar desde imagen o galería' }))) : null;
      qrSection.replaceChildren(); // replaceChildren(null) pintaría "null": se usa append(), que ignora los null
      append(qrSection, [
        saveBox,
        IS_PHONE ? h('p', { class: 'push__or', text: 'o escanea este QR desde otro celular' }) : null,
        qrbox,
        h('div', null, timer),
        IS_PHONE ? null : saveBtn]);
      body.replaceChildren(
        h('div', { class: 'card pay stack' },
          h('span', { class: 'eyebrow', text: 'Tu cuota CoDi' }),
          h('div', { class: 'pay__amount money', text: money(d.amountMxn) }),
          toLine,
          d.simulated ? h('span', null, h('span', { class: 'sim', text: 'Modo desarrollo: el pago se simula' })) : null,
          IS_PHONE ? pushBox : null,
          qrToggle,
          qrSection,
          status,
          h('p', { class: 'lockline' }, icon('lock'), 'Tu dinero va directo de tu banco a la cuenta de quien recibe. Tanda Clara nunca lo toca.'),
          h('p', { class: 'small muted remindline' }, icon('phone'), REMINDER_NOTE),
          IS_PHONE ? null : h('details', { class: 'push__alt' },
            h('summary', { class: 'btn btn--ghost btn--sm', text: '¿Prefieres que te llegue el cobro a tu celular?' }), pushBox)),
        h('div', { class: 'card' },
          h('h2', { text: 'Cómo pagar', style: { 'margin-bottom': '14px' } }),
          h('ol', { class: 'howto' },
            h('li', null, h('div', null, h('b', { text: 'Abre tu app bancaria' }), h('span', { text: 'BBVA, Banorte, Santander, Nu… cualquiera con CoDi.' }))),
            h('li', null, h('div', null, h('b', { text: 'Entra a CoDi → Escanear QR' }), h('span', { text: 'A veces aparece como "Pagar con CoDi" o "Cobros digitales".' }))),
            h('li', null, h('div', null, h('b', { text: 'Escanea y confirma el pago' }), h('span', { text: 'Esta pantalla se pone verde sola cuando llega. No necesitas mandar captura.' })))),
          h('details', { style: { 'margin-top': '16px' } },
            h('summary', { class: 'btn btn--ghost btn--sm', text: '¿Estás en el mismo celular?' }),
            h('div', { class: 'stack', style: { 'margin-top': '10px' } },
              h('p', { class: 'small muted', text: 'Toca «Guardar imagen del QR» (o toma captura) y ábrela desde la opción "Pagar desde imagen" o "Galería" de CoDi en tu app.' }),
              qrString ? h('div', { class: 'qrtext', text: qrString }) : null,
              qrString ? h('button', { class: 'linkbtn', type: 'button', onclick: () => copyText(qrString, 'Código CoDi copiado') }, 'Copiar código CoDi (avanzado)') : null))),
        h('div', { class: 'card stack' },
          h('h2', { text: '¿Alguien más no ha pagado?' }),
          h('p', { class: 'small muted', text: 'Manda al grupo quién falta con el link de la tanda. Solo van nombres abreviados, nunca teléfonos.' }),
          h('button', { class: 'btn btn--sm btn--block', type: 'button', 'data-fk': 'remind', onclick: (e) => remindGroup(e.currentTarget) }, icon('chat'), 'Mandar recordatorio por WhatsApp')));
      wrap.replaceChildren(backLink(base, 'Volver al libro'), body);
      const h1 = h('h1', { class: 'sr-only', text: `Pagar mi cuota de la ronda ${n}` });
      wrap.prepend(h1);

      // Cuenta regresiva
      const upd = () => {
        const left = Math.max(0, Math.round((d.expiresAtMs - Date.now()) / 1000));
        const mm = Math.floor(left / 60), ss = left % 60;
        timer.replaceChildren(icon('clock'), left > 0 ? `Vence en ${mm}:${String(ss).padStart(2, '0')}` : 'QR vencido');
        timer.className = `timer${left < 120 ? ' timer--low' : ''}`;
        timer.setAttribute('aria-label', left > 0 ? `El QR vence en ${mm} minutos` : 'El QR venció');
        if (left <= 0) expired();
      };
      upd();
      tick = setInterval(upd, 1000);

      // Polling al libro hasta ver la cuota pagada
      poll = poller(async () => {
        const led = await api(`/tandas/${encodeURIComponent(tid)}`);
        lastLedger = led;
        const r = (led.rounds || []).find((x) => x.round === n);
        if (!r) return;
        roundObj = r;
        if (!recipientName && r.recipient) {
          recipientName = r.recipient.name;
          toLine.replaceChildren(`Ronda ${n} · para `, h('b', { text: `#${r.recipient.slot} ${r.recipient.name}` }), ' directo por CoDi');
        }
        const mine = (r.contributions || []).find((c) => c.slot === me.slot);
        if (mine && mine.status === 'paid') paid(mine, r);
        else if (mine && mine.status === 'mismatch') setStatus('mismatch');
      }, POLL_MS, POLL_MAX_MS);
      poll.now();
      void roundObj;
    }

    function setStatus(kind, extra) {
      status.className = `waiting${kind === 'paid' ? ' waiting--paid' : ''}`;
      if (kind === 'waiting') status.replaceChildren(h('span', { class: 'dots', 'aria-hidden': 'true' }, h('i'), h('i'), h('i')), 'Esperando tu pago…');
      if (kind === 'paid') status.replaceChildren(icon('check'), extra || 'Pagada ✓');
      if (kind === 'mismatch') status.replaceChildren(icon('alert'), 'Recibimos un monto distinto. Quien organiza lo revisará.');
      if (kind === 'expired') status.replaceChildren(icon('clock'), 'Este QR venció.');
    }

    function paid(c, r) {
      if (poll) poll.stop();
      clearInterval(tick);
      clearInterval(pushTick);
      pushBox.hidden = true;
      expandQr(); // que se vea la palomita aunque el QR estuviera escondido tras la solicitud al cel
      body.querySelectorAll('.push__or, .push__alt, .savebox, .remindline, [data-fk="save-qr"]').forEach((x) => { x.hidden = true; });
      sessionStorage.removeItem(cacheKey);
      // Un QR CoDi puede pagarse varias veces mientras no venza: lo ocultamos en cuanto se registra el pago.
      qrbox.className = 'qrbox qrbox--paid';
      qrbox.replaceChildren(h('div', { class: 'qrbox__overlay' }, h('div', { class: 'bigcheck' }, icon('check'))));
      timer.hidden = true;
      setStatus('paid', '¡Pagada!');
      const amt = body.querySelector('.pay__amount');
      if (amt) {
        const who = r && r.recipient ? r.recipient.name : 'quien recibe';
        amt.before(h('p', { class: 'paidhead' }, '¡Listo! Tu pago llegó'));
        amt.classList.add('pay__amount--paid');
        const to = body.querySelector('.pay__to');
        if (to) to.textContent = `Ya está en la cuenta de ${who} · ronda ${n} cumplida`;
        const eb = body.querySelector('.pay .eyebrow');
        if (eb) eb.hidden = true;
      }
      if (c.trackingKey) status.append(h('span', { class: 'trk-line' }, 'Clave de rastreo ', h('span', { class: 'trk', text: c.trackingKey })));
      announce(`¡Pago recibido! Tu cuota de la ronda ${n} quedó registrada${c.trackingKey ? ` con clave de rastreo ${c.trackingKey}` : ''}.`, true);
      confetti();
      const card = body.firstChild;
      // Sin redirección automática: que alcance a copiar la clave o avisar al grupo.
      const back = h('a', { class: 'btn btn--jade btn--lg btn--block', href: base, 'data-fk': 'paid-ledger' }, 'Ver el libro');
      const led = lastLedger || {};
      const tName = (led.tanda && led.tanda.name) || me.tandaName || '';
      const myName = c.name || ''; // nombre abreviado público del libro (nunca teléfono ni CLABE)
      const waText = `Ya pagué mi cuota de la ronda ${n} de la tanda "${tName}" por CoDi.${myName ? ` — ${myName}` : ''}\n` +
        `Se ve en el libro público: ${shareLink(tid)}`;
      card.append(h('div', { class: 'stack paidacts' },
        back,
        h('button', { class: 'btn btn--wa btn--block', type: 'button', 'data-fk': 'paid-wa', onclick: () => shareToWhatsApp(waText) }, icon('chat'), 'Avisar al grupo que ya pagué'),
        c.trackingKey ? h('button', { class: 'btn btn--sm btn--block', type: 'button', 'data-fk': 'paid-trk', onclick: () => copyText(String(c.trackingKey), 'Clave de rastreo copiada') }, icon('copy'), 'Copiar clave de rastreo') : null));
      back.focus({ preventScroll: true });
    }

    function expired() {
      clearInterval(tick);
      if (poll) poll.now(); // última revisión por si pagó justo antes
      sessionStorage.removeItem(cacheKey);
      qrbox.className = 'qrbox qrbox--expired';
      setStatus('expired');
      body.querySelectorAll('[data-fk="save-qr"]').forEach((b) => { b.disabled = true; });
      if (!qrbox.querySelector('.qrbox__overlay')) {
        qrbox.append(h('div', { class: 'qrbox__overlay qrbox__overlay--expired' },
          h('div', { class: 'expired' },
            h('b', { class: 'expired__tag' }, icon('clock'), 'QR vencido'),
            h('button', { class: 'btn btn--primary', type: 'button', 'data-fk': 'new-qr', onclick: () => start(true) }, icon('qr'), 'Generar un QR nuevo'))));
      }
      expandQr();
    }

    start(false);
    return {
      el: wrap, title: `Pagar ronda ${n} · Tanda Clara`,
      destroy() { destroyed = true; if (poll) poll.stop(); clearInterval(tick); clearInterval(pushTick); },
    };
  }

  // Link de acceso reemitido por quien organiza: guarda el token y lo quita de la URL/historial.
  function AccessView(tid, q) {
    const mid = q.get('m') || '', tok = q.get('k') || '', slot = Number(q.get('s')) || null, exp = Number(q.get('e')) || null;
    const prev = getMe(tid);
    const ok = validId(mid) && /^v1\.\d{1,12}\.\d{1,6}\.[0-9a-f]{64}$/.test(tok);
    if (ok && prev && prev.memberId !== mid && prev.isOrganizer) {
      return { el: h('section', { class: 'view' }, emptyState('Este link es para otra persona', 'Tú organizas esta tanda desde este celular. Mándale el link a quien perdió su acceso.', h('a', { class: 'btn btn--primary', href: `#/t/${encodeURIComponent(tid)}`, text: 'Ver la tanda' }))), title: 'Acceso · Tanda Clara' };
    }
    if (!ok) {
      return { el: h('section', { class: 'view' }, emptyState('Link de acceso no válido', 'Pide a quien organiza que te lo vuelva a mandar.', h('a', { class: 'btn btn--primary', href: '#/', text: 'Ir al inicio' }))), title: 'Acceso · Tanda Clara' };
    }
    const same = prev && prev.memberId === mid;
    setMe(tid, Object.assign(same ? {} : { name: '', clabeLast4: '', isOrganizer: false, tandaName: '' },
      { memberId: mid, token: tok, slot, tokenExpiresAt: exp, tokenRefreshAfter: exp ? exp - 15 * 86400 : null, joinedAt: Date.now() }));
    setTimeout(() => { location.replace(`#/t/${encodeURIComponent(tid)}`); toast('Listo: recuperaste tu acceso a la tanda.', 'ok'); }, 0);
    return { el: h('section', { class: 'view' }, h('p', { class: 'muted', text: 'Recuperando tu acceso…' })), title: 'Acceso · Tanda Clara' };
  }

  function NotFoundView() {
    return { el: h('section', { class: 'view' }, emptyState('Esta página no existe', 'Revisa el link o vuelve al inicio.', h('a', { class: 'btn btn--primary', href: '#/', text: 'Ir al inicio' }))), title: 'No encontrada · Tanda Clara' };
  }

  // ======================================================================= Router
  let current = null;
  function route() {
    if (current && current.destroy) current.destroy();
    current = null;
    document.querySelectorAll('dialog').forEach((d) => d.remove());
    const raw = (location.hash || '#/').slice(1);
    const [path, qs] = raw.split('?');
    const parts = path.split('/').filter(Boolean).map((p) => { try { return decodeURIComponent(p); } catch (_) { return ''; } });
    const q = new URLSearchParams(qs || '');
    let view = null;
    if (!parts.length) view = HomeView();
    else if (parts[0] === 'crear' && parts.length === 1) view = CreateView();
    else if (parts[0] === 'abrir' && parts.length === 1) view = OpenView();
    else if (parts[0] === 't' && validId(parts[1])) {
      if (parts.length === 2) view = LedgerView(parts[1]);
      else if (parts[2] === 'unirme' && parts.length === 3) view = JoinView(parts[1], q);
      else if (parts[2] === 'acceso' && parts.length === 3) view = AccessView(parts[1], q);
      else if (parts[2] === 'pagar' && /^\d{1,2}$/.test(parts[3] || '') && parts.length === 4) view = PayView(parts[1], Number(parts[3]));
    }
    if (!view) view = NotFoundView();
    const app = $('#app');
    app.replaceChildren(view.el);
    current = view;
    document.title = view.title || 'Tanda Clara';
    window.scrollTo(0, 0);
    requestAnimationFrame(() => {
      const h1 = app.querySelector('h1');
      if (h1) { h1.setAttribute('tabindex', '-1'); h1.focus({ preventScroll: true }); } else app.focus({ preventScroll: true });
    });
  }

  function onlineState() { $('#offline').hidden = navigator.onLine; }
  window.addEventListener('online', () => { onlineState(); toast('Conexión recuperada', 'ok'); });
  window.addEventListener('offline', onlineState);
  window.addEventListener('hashchange', route);
  onlineState();
  route();

  // Expuesto solo para pruebas e2e (sin datos sensibles).
  window.TandaClara = { version: '1.0.0', apiBase: API_BASE, isValidClabe };
})();
