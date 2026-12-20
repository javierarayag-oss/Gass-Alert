(function (root) {
  'use strict';
  const sizes = [5, 11, 15, 45];
  function recipients(emails, chats) {
    const split = s => [...new Set(s.split(/[,;\n]+/).map(x => x.trim()).filter(Boolean))];
    const email = split(emails), telegram = split(chats);
    if (email.length > 20 || telegram.length > 20) throw Error('Máximo 20 destinatarios por canal.');
    if (email.some(x => x.length > 254 || !/^[^\s@<>]+@[^\s@<>]+\.[^\s@<>]+$/.test(x))) throw Error('Revisa las direcciones de correo.');
    if (telegram.some(x => !/^-?[1-9][0-9]{0,19}$/.test(x))) throw Error('Telegram usa el chat ID numérico, no el número de teléfono.');
    return {email, telegram};
  }
  function cylinder(size, tare) {
    if (!sizes.includes(size)) throw Error('Selecciona el tamaño del cilindro.');
    if (!Number.isFinite(tare) || tare <= 0 || tare > 100) throw Error('Ingresa la tara grabada en el cilindro.');
    return {nominal_kg: size, tare_kg: tare};
  }
  function simulate(device, percent) {
    if (!Number.isFinite(percent) || percent < 0 || percent > 100) throw Error('Nivel simulado inválido.');
    return {...device, percent, gas_kg: device.nominal_kg * percent / 100,
      last_seen: Date.now() / 1000, stale: false, calibrated: true,
      status: percent <= 10 ? 'Nivel crítico' : percent <= 20 ? 'Programa el recambio' : 'Nivel suficiente'};
  }
  function demo() {
    return ['Mi casa', 'Casa de mi suegra', 'Casa de mi papá'].map((name, i) => simulate({
      id: 'gas-0' + (i + 1), name, nominal_kg: 45, tare_kg: 33, cycle: 'demo',
      recipients: {email: [], telegram: []}}, [68, 19, 8][i]));
  }
  const api = {sizes, recipients, cylinder, simulate, demo};
  root.GassModel = api;
  if (typeof module !== 'undefined') module.exports = api;
})(typeof window !== 'undefined' ? window : globalThis);
