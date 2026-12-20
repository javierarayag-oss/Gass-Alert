"""API de administracion para la app. La clave de la app no es la del sensor."""
import copy
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import tempfile


class ApiError(Exception):
    def __init__(self, status, message):
        self.status, self.message = status, message


def save_config(path, config):
    path = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix='.gas-config-', delete=False) as f:
            temporary = f.name
            os.chmod(temporary, 0o600)
            json.dump(config, f, ensure_ascii=False, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
        temporary = None
    finally:
        if temporary:
            os.unlink(temporary)


class AppApi:
    def __init__(self, monitor, persist=None, live=False):
        self.monitor, self.persist, self.live = monitor, persist, live

    def authorized(self, token):
        expected = self.monitor.config.get('admin_token')
        return (isinstance(expected, str) and isinstance(token, str) and len(expected) >= 32
                and expected.isascii() and token.isascii() and hmac.compare_digest(expected, token))

    def devices(self):
        m = self.monitor
        result = []
        for device, cfg in m.config['devices'].items():
            row = m.db.execute('SELECT * FROM state WHERE device=?', (device,)).fetchone()
            seen = row['last_seen'] if row and row['seq'] is not None else None
            stale = seen is None or m.clock() - seen > m.config['offline_seconds']
            result.append({
                'id': device, 'name': cfg['name'], 'nominal_kg': cfg['nominal_kg'],
                'tare_kg': cfg.get('tare_kg'), 'calibrated': bool(cfg.get('calibration')),
                'gas_kg': row['gas'] if row else None, 'percent': row['percent'] if row else None,
                'last_seen': seen, 'stale': stale,
                'status': 'Sin lecturas del sensor' if seen is None else row['status'],
                'recipients': copy.deepcopy(cfg['recipients']), 'cycle': cfg['cycle']})
        return {'devices': result, 'revision': m.config.get('settings_revision', 0),
                'delivery_mode': 'live' if self.live else 'dry-run', 'server_time': m.clock()}

    @staticmethod
    def validate_recipients(value):
        if not isinstance(value, dict) or set(value) != {'email', 'telegram'}:
            raise ApiError(400, 'Define listas de correo y Telegram')
        cleaned = {}
        for channel, entries in value.items():
            if not isinstance(entries, list) or len(entries) > 20:
                raise ApiError(400, 'Maximo 20 destinatarios por canal')
            cleaned[channel] = []
            for entry in entries:
                if not isinstance(entry, str):
                    raise ApiError(400, 'Destinatario invalido')
                entry = entry.strip()
                pattern = r'[^\s@<>\r\n]+@[^\s@<>\r\n]+\.[^\s@<>\r\n]+' if channel == 'email' else r'-?[1-9][0-9]{0,19}'
                if len(entry) > 254 or not re.fullmatch(pattern, entry):
                    raise ApiError(400, 'Correo o identificador de Telegram invalido')
                if entry not in cleaned[channel]:
                    cleaned[channel].append(entry)
        return cleaned

    @staticmethod
    def name(value):
        if not isinstance(value, str) or not value.strip() or len(value.strip()) > 60 or any(ord(c) < 32 for c in value):
            raise ApiError(400, 'Nombre requerido, maximo 60 caracteres')
        return value.strip()

    @staticmethod
    def cylinder(body):
        nominal, tare = body.get('nominal_kg'), body.get('tare_kg')
        if type(nominal) is not int or nominal not in (5, 11, 15, 45):
            raise ApiError(400, 'Selecciona 5, 11, 15 o 45 kg')
        if type(tare) not in (int, float) or not math.isfinite(tare) or not 0 < tare <= 100:
            raise ApiError(400, 'Ingresa la tara real grabada en el cilindro')
        return nominal, tare

    def handle(self, method, path, token, body=None):
        try:
            if not self.authorized(token):
                raise ApiError(401, 'Clave de administrador incorrecta o no configurada')
            if method == 'GET' and path == '/api/v1/devices':
                return 200, self.devices()
            if method != 'POST':
                raise ApiError(404, 'Ruta no disponible')
            match = re.fullmatch(r'/api/v1/devices(?:/([a-z0-9][a-z0-9-]{0,31})/(settings|replace))?', path)
            if not match:
                raise ApiError(404, 'Ruta no disponible')
            if not isinstance(body, dict):
                raise ApiError(400, 'Objeto JSON requerido')
            revision = self.monitor.config.get('settings_revision', 0)
            if type(body.get('revision')) is not int or body['revision'] != revision:
                raise ApiError(409, 'La configuracion cambio. Actualiza y vuelve a intentar')
            if self.persist is None:
                raise ApiError(503, 'El receptor no permite guardar configuracion')
            new = copy.deepcopy(self.monitor.config)
            device, action = match.groups()
            if device and device not in new['devices']:
                raise ApiError(404, 'Medidor no encontrado')
            replaced = False
            if device is None:
                if set(body) != {'revision', 'id', 'name', 'nominal_kg', 'tare_kg'}:
                    raise ApiError(400, 'Campos no permitidos')
                device = body.get('id')
                if not isinstance(device, str) or not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,31}', device):
                    raise ApiError(400, 'ID: letras minusculas, numeros y guiones')
                if device in new['devices']:
                    raise ApiError(409, 'Ese medidor ya existe')
                if len(new['devices']) >= 5:
                    raise ApiError(400, 'Este prototipo admite cinco medidores')
                nominal, tare = self.cylinder(body)
                new['devices'][device] = {
                    'name': self.name(body.get('name')), 'token': secrets.token_urlsafe(32),
                    'cycle': 'app-' + secrets.token_hex(8), 'nominal_kg': nominal, 'tare_kg': tare,
                    'accessory_kg': 0, 'max_cylinder_kg': 100, 'calibration': None,
                    'recipients': {'telegram': [], 'email': []}}
                replaced = True
            elif action == 'settings':
                if set(body) != {'revision', 'name', 'recipients'}:
                    raise ApiError(400, 'Campos no permitidos')
                new['devices'][device]['name'] = self.name(body.get('name'))
                new['devices'][device]['recipients'] = self.validate_recipients(body.get('recipients'))
            elif action == 'replace':
                if set(body) != {'revision', 'nominal_kg', 'tare_kg'}:
                    raise ApiError(400, 'Campos no permitidos')
                nominal, tare = self.cylinder(body)
                new['devices'][device].update(nominal_kg=nominal, tare_kg=tare,
                                               cycle='app-' + secrets.token_hex(8))
                replaced = True
            new['settings_revision'] = revision + 1
            try:
                self.persist(new)
            except OSError:
                raise ApiError(503, 'No se pudo guardar; la configuracion sigue igual')
            m = self.monitor
            m.config.clear()
            m.config.update(new)
            if replaced:
                m.db.execute('DELETE FROM state WHERE device=?', (device,))
                m.db.execute('INSERT INTO state(device,cycle,last_seen) VALUES(?,?,?)',
                             (device, new['devices'][device]['cycle'], m.clock()))
                m.db.execute("UPDATE outbox SET status='cancelled' WHERE device=? AND status='pending'", (device,))
            else:
                # Revocacion inmediata, tambien para reintentos que ya estaban en cola.
                allowed = new['devices'][device]['recipients']
                for row in m.db.execute("SELECT id,channel,recipient FROM outbox WHERE device=? AND status='pending'", (device,)).fetchall():
                    if row['recipient'] not in allowed.get(row['channel'], []):
                        m.db.execute("UPDATE outbox SET status='cancelled' WHERE id=?", (row['id'],))
            m.db.commit()
            return 200, self.devices()
        except ApiError as exc:
            return exc.status, {'error': exc.message}
