(function () {
  'use strict';
  const M = window.GassModel, content = document.getElementById('content');
  const state = {mode: localStorage.getItem('gass-mode') || 'demo', page: 'home', selected: null,
    devices: [], revision: 0, delivery: 'dry-run', configured: false, url: '', loading: false, updated: null};
  let demo;
  try { demo = JSON.parse(localStorage.getItem('gass-demo') || 'null'); } catch (_) {}
  if (!Array.isArray(demo) || !demo.length) demo = M.demo();
  const pending = new Map(); let sequence = 0;
  function native(action, values = {}) {
    return new Promise((resolve, reject) => {
      if (!window.GassAndroid) { reject(Error('La conexión al servidor está disponible en la APK de Android.')); return; }
      const id = String(++sequence);
      const timer = setTimeout(() => { pending.delete(id); reject(Error('La conexión tardó demasiado.')); }, 30000);
      pending.set(id, {resolve, reject, timer});
      window.GassAndroid.call(JSON.stringify({id, action, ...values}));
    });
  }
  window.GassNativeReply = reply => {
    const p = pending.get(reply.id); if (!p) return;
    clearTimeout(p.timer); pending.delete(reply.id);
    reply.ok ? p.resolve(reply.data) : p.reject(Error(reply.error || 'No se pudo completar la operación.'));
  };
  function node(tag, cls = '', label) { const n = document.createElement(tag); n.className = cls; if (label !== undefined) n.textContent = label; return n; }
  function button(label, fn, cls = 'primary') { const n = node('button', cls, label); n.type = 'button'; n.onclick = fn; return n; }
  function message(text, success = false) { const n = document.getElementById('notice'); n.textContent = text; n.className = 'notice' + (success ? ' success' : ''); n.hidden = !text; }
  function saveDemo() { localStorage.setItem('gass-demo', JSON.stringify(demo)); }
  function list() { return state.mode === 'demo' ? demo : state.devices; }
  function current() { return list().find(d => d.id === state.selected); }
  function number(value, digits = 1) { return Number(value).toLocaleString('es-CL', {maximumFractionDigits: digits, minimumFractionDigits: digits}); }
  function age(seen) {
    if (!seen) return 'Sin lectura';
    const min = Math.max(0, Math.floor((Date.now() / 1000 - seen) / 60));
    if (state.mode === 'demo') return 'Lectura simulada';
    return min < 1 ? 'Hace un momento' : min < 60 ? 'Hace ' + min + ' min' : new Date(seen * 1000).toLocaleString('es-CL');
  }
  function stale(d) { return state.mode !== 'demo' && (d.stale || !d.last_seen || Date.now() / 1000 - d.last_seen > 900); }
  function tier(d) { return d.percent === null || d.percent === undefined ? '' : d.percent <= 10 ? 'critical' : d.percent <= 20 ? 'warn' : ''; }
  function banner() {
    const b = document.getElementById('mode-banner');
    b.className = 'mode-banner' + (state.mode === 'real' && state.delivery === 'live' ? ' connected' : '');
    b.textContent = state.mode === 'demo' ? 'Demostración · datos simulados · sin envíos' :
      state.delivery === 'live' ? 'Conectado · avisos gestionados por tu servidor' : 'Conectado · el servidor tiene los envíos desactivados';
  }
  function heading(title, subtitle) { content.append(node('h1', '', title)); if (subtitle) content.append(node('p', 'intro', subtitle)); }
  function deviceCard(d, detail = false) {
    const c = node(detail ? 'section' : 'button', 'card device-card' + (detail ? ' detail-card' : ''));
    if (!detail) { c.type = 'button'; c.onclick = () => { state.selected = d.id; state.page = 'detail'; render(); }; }
    const head = node('div', 'device-head'); head.append(node('div', 'device-name', d.name), node('span', 'size-badge', d.nominal_kg + ' kg')); c.append(head);
    const row = node('div', 'amount-row'), valid = typeof d.gas_kg === 'number' && typeof d.percent === 'number';
    row.append(node('span', 'amount', valid ? number(d.gas_kg) : '—'), node('span', 'unit', 'kg disponibles'), node('span', 'percent', valid ? number(d.percent, 0) + '%' : '—'));
    c.append(row);
    const meter = node('div', 'meter'); meter.setAttribute('role', 'progressbar'); meter.setAttribute('aria-label', 'Gas restante');
    meter.setAttribute('aria-valuemin', '0'); meter.setAttribute('aria-valuemax', '100');
    if (valid) meter.setAttribute('aria-valuenow', String(d.percent)); else meter.setAttribute('aria-valuetext', 'Sin lectura');
    const fill = node('div', 'meter-fill ' + tier(d)); fill.style.width = valid ? Math.max(0, Math.min(100, d.percent)) + '%' : '0%'; meter.append(fill); c.append(meter);
    const meta = node('div', 'device-meta');
    const status = stale(d) ? 'Datos desactualizados' : !d.calibrated ? 'Pendiente de calibración' : d.status;
    meta.append(node('span', stale(d) ? 'warn-text' : tier(d) + '-text', status), node('span', '', age(d.last_seen))); c.append(meta);
    return c;
  }
  async function refresh(silent = false) {
    if (state.mode === 'demo' || state.loading) return;
    state.loading = true;
    try {
      const data = await native('api', {method: 'GET', path: '/api/v1/devices'});
      apply(data); if (!silent) message('Lecturas actualizadas.', true);
    } catch (e) { message(e.message + ' Los datos anteriores pueden estar desactualizados.'); }
    finally { state.loading = false; if (state.page === 'home' || state.page === 'detail') render(); }
  }
  function apply(data) {
    if (!Array.isArray(data.devices)) throw Error('Respuesta de servidor no válida.');
    state.devices = data.devices; state.revision = data.revision; state.delivery = data.delivery_mode; state.updated = Date.now(); banner();
  }
  async function change(path, body) {
    const data = await native('api', {method: 'POST', path, body: {revision: state.revision, ...body}});
    apply(data);
  }
  function home() {
    const top = node('div', 'toolbar'), intro = node('div'); intro.append(node('h1', '', 'Tus medidores'), node('p', 'intro', 'Cada casa, bajo control.')); top.append(intro);
    if (state.mode === 'real') top.append(button('Actualizar', () => refresh(), 'secondary')); content.append(top);
    if (!list().length) content.append(node('p', 'empty', state.mode === 'demo' ? 'Agrega tu primer medidor.' : 'Conecta tu servidor desde Ajustes para ver las lecturas.'));
    for (const d of list()) content.append(deviceCard(d));
    if (list().length < 5) content.append(button('+ Agregar medidor', addDevice, 'secondary wide'));
    content.append(node('p', 'subtle', state.mode === 'demo' ? 'Los valores son ficticios. Puedes simular consumo al abrir un medidor.' : 'Los avisos por Telegram y correo se envían desde el servicio, aunque cierres esta app.'));
  }
  function detail() {
    const d = current(); if (!d) { state.page = 'home'; home(); return; }
    content.append(button('‹ Volver a medidores', () => { state.page = 'home'; render(); }, 'text-button'));
    content.append(deviceCard(d, true));
    const actions = node('div', 'actions'); actions.append(button('Destinatarios', () => editDevice(d)), button('Cambiar cilindro', () => replaceCylinder(d), 'secondary')); content.append(actions);
    const meta = node('section', 'card'); meta.append(node('h2', '', 'Cilindro actual'));
    for (const [title, value] of [['Capacidad', d.nominal_kg + ' kg'], ['Tara del envase', d.tare_kg ? number(d.tare_kg, 2) + ' kg' : 'Por registrar'], ['Medidor', d.id]]) {
      const r = node('div', 'channel'); r.append(node('span', '', title), node('span', '', value)); meta.append(r);
    }
    content.append(meta);
    if (state.mode === 'demo') {
      const sim = node('section', 'card simulation'); sim.append(node('h2', '', 'Simular consumo'));
      const field = node('label', 'field', 'Gas restante: ' + number(d.percent, 0) + '%'), range = document.createElement('input');
      range.type = 'range'; range.min = '0'; range.max = '100'; range.value = d.percent; range.setAttribute('aria-label', 'Nivel simulado de gas');
      range.oninput = () => { const index = demo.findIndex(x => x.id === d.id); demo[index] = M.simulate(d, Number(range.value)); field.firstChild.textContent = 'Gas restante: ' + range.value + '%'; };
      range.onchange = () => { saveDemo(); render(); }; field.append(range); sim.append(field, node('p', 'subtle', 'Solo cambia esta demostración. No envía avisos reales.')); content.append(sim);
    }
    content.append(node('p', 'subtle', 'La tara se lee en cada cilindro. El porcentaje es una estimación del prototipo.'));
  }
  function alerts() {
    heading('A quién avisamos', 'Solo los destinatarios que configures para cada medidor.');
    const note = node('section', 'card'); note.append(node('h2', '', 'Avisos al 20% y 10%'), node('p', 'subtle', 'El receptor confirma tres lecturas consecutivas y evita repetir el mismo aviso durante un recambio.')); content.append(note);
    for (const d of list()) {
      const card = node('section', 'card'); card.append(node('h2', '', d.name));
      for (const channel of ['telegram', 'email']) {
        const values = d.recipients[channel] || [];
        card.append(node('h3', 'section-label', channel === 'telegram' ? 'Telegram' : 'Correo'));
        card.append(node('p', 'recipient-list', values.length ? values.join(' · ') : 'Sin destinatarios configurados'));
      }
      card.append(button('Configurar destinatarios', () => editDevice(d), 'secondary wide')); content.append(card);
    }
  }
  function field(parent, label, value = '', type = 'text', hint = '') {
    const f = node('label', 'field', label), input = document.createElement(type === 'textarea' ? 'textarea' : 'input');
    if (type !== 'textarea') input.type = type; input.value = value; f.append(input); if (hint) f.append(node('small', '', hint)); parent.append(f); return input;
  }
  function selectCylinder(parent, value) {
    const label = node('label', 'field', 'Capacidad del cilindro'), input = document.createElement('select');
    for (const size of [45, 15, 11, 5]) { const o = node('option', '', size + ' kg'); o.value = String(size); input.append(o); }
    input.value = String(value); label.append(input); parent.append(label); return input;
  }
  function modal(title, builder, saveLabel, save) {
    const dialog = document.getElementById('modal'), box = document.getElementById('modal-content'); box.replaceChildren(node('h2', '', title));
    const form = node('div'); box.append(form); const values = builder(form); const error = node('p', 'critical-text subtle'); error.setAttribute('role', 'alert'); box.append(error);
    const actions = node('div', 'dialog-actions'), cancel = button('Cancelar', () => dialog.close(), 'secondary');
    const submit = button(saveLabel, async () => {
      submit.disabled = true; cancel.disabled = true;
      try { await save(values); dialog.close(); message(state.mode === 'demo' ? 'Cambios guardados en la demostración.' : 'Configuración guardada en el servidor.', true); render(); }
      catch (e) { error.textContent = e.message; }
      finally { submit.disabled = false; cancel.disabled = false; }
    }); actions.append(cancel, submit); box.append(actions); dialog.showModal();
  }
  function editDevice(d) {
    modal('Destinatarios de ' + d.name, form => ({
      name: field(form, 'Nombre de la casa', d.name),
      email: field(form, 'Correos autorizados', d.recipients.email.join('\n'), 'textarea', 'Una dirección por línea. Una lista vacía no envía a nadie.'),
      telegram: field(form, 'Chat ID de Telegram', d.recipients.telegram.join('\n'), 'textarea', 'ID numérico del chat con tu bot. No uses el teléfono ni @usuario.')
    }), 'Guardar', async v => {
      const name = v.name.value.trim(); if (!name || name.length > 60) throw Error('Escribe un nombre de hasta 60 caracteres.');
      const recipients = M.recipients(v.email.value, v.telegram.value);
      if (state.mode === 'demo') { Object.assign(d, {name, recipients}); saveDemo(); }
      else await change('/api/v1/devices/' + d.id + '/settings', {name, recipients});
    });
  }
  function replaceCylinder(d) {
    modal('Registrar recambio', form => {
      form.append(node('p', 'subtle', 'Actualiza la tara grabada en el nuevo envase. Esto rearma los avisos; no hace cero en la balanza.'));
      return {size: selectCylinder(form, d.nominal_kg), tare: field(form, 'Tara del nuevo cilindro (kg)', d.tare_kg || '', 'number')};
    }, 'Registrar', async v => {
      const config = M.cylinder(Number(v.size.value), Number(v.tare.value));
      if (state.mode === 'demo') { const i = demo.findIndex(x => x.id === d.id); demo[i] = M.simulate({...d, ...config}, 100); saveDemo(); }
      else await change('/api/v1/devices/' + d.id + '/replace', config);
    });
  }
  function addDevice() {
    modal('Agregar medidor', form => ({id: field(form, 'ID del medidor', 'gas-0' + (list().length + 1)),
      name: field(form, 'Nombre de la casa', ''), size: selectCylinder(form, 45), tare: field(form, 'Tara del cilindro (kg)', '', 'number')
    }), 'Agregar', async v => {
      const id = v.id.value.trim(), name = v.name.value.trim();
      if (!/^[a-z0-9][a-z0-9-]{0,31}$/.test(id) || list().some(d => d.id === id)) throw Error('Usa un ID único con letras minúsculas, números y guiones.');
      if (!name || name.length > 60) throw Error('Escribe un nombre de hasta 60 caracteres.');
      const config = M.cylinder(Number(v.size.value), Number(v.tare.value));
      if (state.mode === 'demo') { demo.push(M.simulate({id, name, ...config, recipients: {email: [], telegram: []}}, 100)); saveDemo(); }
      else await change('/api/v1/devices', {id, name, ...config});
    });
  }
  function settings() {
    heading('Ajustes', 'Conecta la app a tu servicio Gass Alert.');
    const mode = node('section', 'card'); mode.append(node('h2', '', 'Modo de uso'));
    const actions = node('div', 'actions'); actions.append(button('Demostración', () => { state.mode = 'demo'; localStorage.setItem('gass-mode', 'demo'); message(''); render(); }, state.mode === 'demo' ? 'primary' : 'secondary'));
    if (state.configured) actions.append(button('Mis medidores', () => { state.mode = 'real'; localStorage.setItem('gass-mode', 'real'); state.page = 'home'; render(); refresh(); }, 'secondary'));
    mode.append(actions, node('p', 'subtle', 'La demostración funciona sin balanza y sin conexión.')); content.append(mode);
    const card = node('section', 'card'); card.append(node('h2', '', 'Conectar mi servidor'));
    const url = field(card, 'Dirección HTTPS', state.url, 'url', 'Ejemplo: https://gas.tudominio.cl'), token = field(card, 'Clave de administrador', '', 'password', 'Usa admin_token del receptor. La clave del sensor es distinta.');
    token.autocomplete = 'off';
    const connect = button('Conectar y comprobar', async () => {
      connect.disabled = true;
      try {
        const data = await native('connect', {url: url.value.trim(), token: token.value.trim()});
        token.value = ''; state.url = url.value.trim(); state.configured = true; state.mode = 'real'; localStorage.setItem('gass-mode', 'real'); apply(data);
        state.page = 'home'; message('Conexión comprobada.', true); render();
      } catch (e) { message(e.message); }
      finally { connect.disabled = false; }
    }, 'primary wide'); card.append(connect);
    if (state.configured) card.append(button('Olvidar conexión', async () => {
      try { await native('disconnect'); state.configured = false; state.url = ''; state.devices = []; state.mode = 'demo'; localStorage.setItem('gass-mode', 'demo'); message('Conexión eliminada del celular.', true); render(); }
      catch (e) { message(e.message); }
    }, 'text-button'));
    content.append(card);
    const about = node('section', 'card'); about.append(node('h2', '', 'Gass Alert 0.2'), node('p', 'subtle', 'Prototipo para cinco equipos. La app usa pantallas integradas en el APK y guarda la clave mediante Android Keystore. Los avisos salen del receptor; no dependen de que esta pantalla esté abierta.')); content.append(about);
  }
  function render() {
    banner(); content.replaceChildren();
    document.querySelectorAll('[data-tab]').forEach(b => { const active = b.dataset.tab === state.page || (b.dataset.tab === 'home' && state.page === 'detail'); b.classList.toggle('active', active); b.setAttribute('aria-current', active ? 'page' : 'false'); });
    ({home, detail, alerts, settings}[state.page] || home)();
  }
  document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { state.page = b.dataset.tab; message(''); render(); window.scrollTo(0, 0); });
  window.GassApp = {back() {
    const dialog = document.getElementById('modal'); if (dialog.open) { dialog.close(); return true; }
    if (state.page !== 'home') { state.page = 'home'; render(); return true; } return false;
  }};
  render();
  if (window.GassAndroid) native('info').then(info => {
    state.configured = info.configured; state.url = info.url;
    if (state.mode === 'real' && info.configured) refresh(true);
    else { state.mode = 'demo'; render(); }
  }).catch(e => { state.mode = 'demo'; message(e.message); render(); });
  else if (state.mode !== 'demo') { state.mode = 'demo'; render(); }
  setInterval(() => { if (state.mode === 'real' && document.visibilityState === 'visible' && state.page === 'home') refresh(true); }, 30000);
})();
