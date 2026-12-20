"""Prototipo de banco: HX711 -> HTTP(S) -> alertas a destinatarios permitidos.
Python 3.11+, sin dependencias. Por defecto NO envia mensajes reales.
"""
import argparse
import copy
import hmac
import json
import math
import os
from pathlib import Path
import secrets
import smtplib
import sqlite3
import ssl
import time
import urllib.request
from email.message import EmailMessage
from http.server import BaseHTTPRequestHandler, HTTPServer


class Monitor:
    def __init__(self, config, db_path, clock=time.time):
        self.config, self.clock = config, clock
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
          CREATE TABLE IF NOT EXISTS state (
            device TEXT PRIMARY KEY, cycle TEXT, last_seen REAL, boot TEXT,
            seq INTEGER, candidate INTEGER DEFAULT 0, count INTEGER DEFAULT 0,
            last_sample REAL, percent REAL, gas REAL, offline INTEGER DEFAULT 0,
            status TEXT DEFAULT 'sin lectura');
          CREATE TABLE IF NOT EXISTS events (
            device TEXT, cycle TEXT, kind TEXT,
            PRIMARY KEY(device,cycle,kind));
          CREATE TABLE IF NOT EXISTS outbox (
            id INTEGER PRIMARY KEY, device TEXT, cycle TEXT, kind TEXT,
            channel TEXT, recipient TEXT, message TEXT, status TEXT DEFAULT 'pending',
            attempts INTEGER DEFAULT 0, due REAL DEFAULT 0,
            UNIQUE(device,cycle,kind,channel,recipient));
        """)
        for device, cfg in config['devices'].items():
            self.db.execute('INSERT OR IGNORE INTO state(device,cycle,last_seen) VALUES(?,?,?)',
                            (device, cfg['cycle'], self.clock()))
            row = self.db.execute('SELECT * FROM state WHERE device=?', (device,)).fetchone()
            if row['cycle'] != cfg['cycle']:
                self.db.execute('DELETE FROM state WHERE device=?', (device,))
                self.db.execute('INSERT INTO state(device,cycle,last_seen) VALUES(?,?,?)',
                                (device, cfg['cycle'], self.clock()))
                self.db.execute("UPDATE outbox SET status='cancelled' WHERE device=? AND status='pending'", (device,))
        self.db.commit()

    def authorize(self, device, token):
        cfg = self.config['devices'].get(device)
        return bool(cfg and isinstance(token, str) and token.isascii() and len(cfg.get('token', '')) >= 32 and
                    hmac.compare_digest(cfg['token'], token))

    def queue(self, device, kind, text):
        cfg = self.config['devices'][device]
        # La API de lecturas nunca puede agregar destinatarios.
        inserted = self.db.execute('INSERT OR IGNORE INTO events VALUES(?,?,?)',
                                  (device, cfg['cycle'], kind)).rowcount
        if inserted:
            for channel, recipients in cfg['recipients'].items():
                if channel not in ('telegram', 'email'):
                    raise ValueError('Canal desconocido')
                for recipient in set(recipients):
                    self.db.execute('''INSERT OR IGNORE INTO outbox
                      (device,cycle,kind,channel,recipient,message) VALUES(?,?,?,?,?,?)''',
                      (device, cfg['cycle'], kind, channel, str(recipient), text))

    def ingest(self, device, reading):
        if set(reading) != {'boot', 'seq', 'raw'}:
            raise ValueError('Se requieren solamente boot, seq y raw')
        raw, seq, boot = reading['raw'], reading['seq'], reading['boot']
        if (isinstance(raw, bool) or not isinstance(raw, (float, int)) or
            not math.isfinite(raw) or abs(raw) >= 8388607 or
            type(seq) is not int or seq < 1 or not isinstance(boot, str) or not 1 <= len(boot) <= 80):
            raise ValueError('Lectura invalida o HX711 saturado')
        cfg = self.config['devices'][device]
        row = dict(self.db.execute('SELECT * FROM state WHERE device=?', (device,)).fetchone())
        now = self.clock()
        if row['boot'] == boot and row['seq'] is not None and seq <= row['seq']:
            return {'status': 'duplicada'}
        # Al recuperar lecturas no entregar despues un aviso antiguo de desconexion.
        self.db.execute("UPDATE outbox SET status='cancelled' WHERE device=? AND kind='offline' AND status='pending'", (device,))
        # No cuentan muestras nuevas demasiado rapidas para confirmar un umbral.
        separated = row['last_sample'] is None or now - row['last_sample'] >= self.config['sample_min_seconds']
        gap = row['last_sample'] is not None and now - row['last_sample'] > self.config['offline_seconds']
        if gap or row['boot'] != boot:
            row['candidate'], row['count'] = 0, 0
        cal = cfg.get('calibration')
        percent = gas = None
        status, candidate, count = 'pendiente de calibracion y tara', 0, 0
        if cal and cfg.get('tare_kg') is not None:
            zero, loaded, mass = cal['zero_raw'], cal['loaded_raw'], cal['known_kg']
            nominal = cfg['nominal_kg']
            if (nominal not in (5, 11, 15, 45) or mass <= 0 or loaded == zero or
                cfg['tare_kg'] <= 0):
                raise ValueError('Configuracion de calibracion o cilindro invalida')
            # El cero se obtiene con la plataforma instalada y vacia.
            cylinder = (raw - zero) * mass / (loaded - zero)
            gas = cylinder - cfg['tare_kg'] - cfg.get('accessory_kg', 0)
            if cylinder < cfg['tare_kg'] - 0.5:
                status, gas = 'cilindro ausente o peso inconsistente', None
            elif cylinder > cfg['max_cylinder_kg'] or gas > nominal + 0.5:
                status, gas = 'peso fuera de rango: revisar tara y calibracion', None
            else:
                gas = max(0, gas)
                percent = min(100, 100 * gas / nominal)
                status = 'lectura valida'
                level = 10 if percent <= 10 else 20 if percent <= 20 else 0
                candidate, count = row['candidate'], row['count']
                if separated:
                    count = count + 1 if candidate == level else 1
                    candidate = level
                    if level and count >= self.config['confirm_samples']:
                        if level == 10:
                            # Si la primera lectura estable ya es critica, evitar doble aviso.
                            self.db.execute('INSERT OR IGNORE INTO events VALUES(?,?,?)', (device, cfg['cycle'], 'low20'))
                        self.queue(device, 'low' + str(level),
                                   f"Gas bajo - {cfg['name']}: quedan aprox. {gas:.2f} kg ({percent:.1f}%). "
                                   'Programa el recambio. Estimacion del prototipo.')
        self.db.execute('''UPDATE state SET last_seen=?,boot=?,seq=?,candidate=?,count=?,
          last_sample=?,percent=?,gas=?,offline=0,status=? WHERE device=?''',
          (now, boot, seq, candidate, count,
           now if separated else row['last_sample'], percent, gas, status, device))
        self.db.commit()
        return {'status': status, 'gas_kg': gas, 'percent': percent}

    def tick(self):
        for row in self.db.execute('SELECT * FROM state').fetchall():
            if (row['device'] in self.config['devices'] and
                self.clock() - row['last_seen'] > self.config['offline_seconds'] and not row['offline']):
                name = self.config['devices'][row['device']]['name']
                self.queue(row['device'], 'offline', f'Sin datos - {name}: lectura desactualizada. Revisa energia, Wi-Fi y sensor.')
                self.db.execute("UPDATE state SET offline=1,status='sin datos' WHERE device=?", (row['device'],))
        self.db.commit()

    def dispatch(self, live=False, sender=None):
        for row in self.db.execute("SELECT * FROM outbox WHERE status='pending' AND due<=? ORDER BY id", (self.clock(),)).fetchall():
            cfg = self.config['devices'].get(row['device'])
            allowed = cfg and row['cycle'] == cfg['cycle'] and str(row['recipient']) in [str(x) for x in cfg['recipients'].get(row['channel'], [])]
            if not allowed:
                self.db.execute("UPDATE outbox SET status='cancelled' WHERE id=?", (row['id'],))
            elif not live:
                print(json.dumps({'SIMULACION': True, 'channel': row['channel'], 'recipient': row['recipient'], 'message': row['message']}, ensure_ascii=False))
                self.db.execute("UPDATE outbox SET status='simulated' WHERE id=?", (row['id'],))
            else:
                try:
                    (sender or send_message)(row['channel'], row['recipient'], row['message'])
                    self.db.execute("UPDATE outbox SET status='sent' WHERE id=?", (row['id'],))
                except Exception as exc:
                    # No imprimir tokens, destinatarios ni respuestas externas.
                    attempts = row['attempts'] + 1
                    self.db.execute('UPDATE outbox SET attempts=?,due=? WHERE id=?',
                                    (attempts, self.clock() + min(3600, 30 * 2 ** min(attempts, 7)), row['id']))
                    print(f"Aviso pendiente #{row['id']}: {type(exc).__name__}; se reintentara.")
        self.db.commit()


def send_message(channel, recipient, text):
    if channel == 'telegram':
        token = os.environ['GAS_TELEGRAM_TOKEN']
        data = json.dumps({'chat_id': recipient, 'text': text}).encode()
        req = urllib.request.Request(f'https://api.telegram.org/bot{token}/sendMessage', data,
                                     {'Content-Type': 'application/json'}, method='POST')
        with urllib.request.urlopen(req, timeout=15, context=ssl.create_default_context()) as response:
            if not json.load(response).get('ok'):
                raise RuntimeError('Telegram no acepto el aviso')
    elif channel == 'email':
        msg = EmailMessage()
        msg['From'] = os.environ['GAS_SMTP_FROM']
        msg['To'] = recipient
        msg['Subject'] = text.split(':', 1)[0]
        msg.set_content(text)
        with smtplib.SMTP_SSL(os.environ['GAS_SMTP_HOST'], int(os.environ.get('GAS_SMTP_PORT', '465')),
                              timeout=15, context=ssl.create_default_context()) as smtp:
            smtp.login(os.environ['GAS_SMTP_USER'], os.environ['GAS_SMTP_PASSWORD'])
            refused = smtp.send_message(msg)
            if refused:
                raise RuntimeError('SMTP rechazo el destinatario')
    else:
        raise ValueError('Canal no admitido')


def serve(monitor, port, live, cert=None, key=None, bind='127.0.0.1', config_path=None):
    from app_api import AppApi, save_config
    app_api = AppApi(monitor, (lambda cfg: save_config(config_path, cfg)) if config_path else None, live)
    if bind != '127.0.0.1' and not (cert and key):
        raise ValueError('Para escuchar fuera del PC, proporciona certificado TLS y clave')

    class Handler(BaseHTTPRequestHandler):
        def setup(self):
            super().setup()
            self.connection.settimeout(5)

        def log_message(self, *args):
            pass

        def app_request(self):
            body = None
            try:
                if self.command == 'POST':
                    n = int(self.headers.get('Content-Length', '0'))
                    if not 0 < n <= 16384:
                        self.send_error(413); return
                    body = json.loads(self.rfile.read(n))
                token = self.headers.get('Authorization', '').removeprefix('Bearer ')
                status, result = app_api.handle(self.command, self.path, token, body)
                payload = json.dumps(result, ensure_ascii=False, allow_nan=False).encode()
                self.send_response(status)
                self.send_header('Content-Type', 'application/json; charset=utf-8')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            except (ValueError, TypeError):
                self.send_error(400)
            except TimeoutError:
                self.send_error(408)

        def do_GET(self):
            self.app_request()

        def do_POST(self):
            if self.path.startswith('/api/'):
                self.app_request()
                return
            try:
                if not self.path.startswith('/readings/'):
                    self.send_error(404); return
                device = self.path[len('/readings/'):]
                token = self.headers.get('Authorization', '').removeprefix('Bearer ')
                if not monitor.authorize(device, token):
                    self.send_error(401); return
                n = int(self.headers.get('Content-Length', '0'))
                if not 0 < n <= 2048:
                    self.send_error(413); return
                data = json.loads(self.rfile.read(n))
                if not isinstance(data, dict):
                    raise ValueError('Objeto JSON requerido')
                result = monitor.ingest(device, data)
                payload = json.dumps(result, allow_nan=False).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(payload)))
                self.end_headers(); self.wfile.write(payload)
            except (ValueError, KeyError, TypeError):
                monitor.db.rollback()
                self.send_error(400, 'Lectura o configuracion invalida')
            except TimeoutError:
                monitor.db.rollback()
                self.send_error(408)

    httpd = HTTPServer((bind, port), Handler)
    httpd.timeout = 1
    if cert and key:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
        httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
    print(f"Receptor {'REAL' if live else 'SIMULACION'} en {bind}:{port}. Ctrl+C para terminar.")
    try:
        while True:
            httpd.handle_request()
            monitor.tick()
            monitor.dispatch(live)
    finally:
        httpd.server_close()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=['init', 'demo', 'serve', 'app-key'])
    p.add_argument('--config', default='config.json')
    p.add_argument('--db')
    p.add_argument('--live', action='store_true', help='Habilita envio real; exige credenciales propias')
    p.add_argument('--port', type=int, default=8765)
    p.add_argument('--bind', default='127.0.0.1')
    p.add_argument('--tls-cert'); p.add_argument('--tls-key')
    args = p.parse_args()
    if args.action == 'init':
        config = json.loads(Path(__file__).with_name('config.example.json').read_text())
        for cfg in config['devices'].values():
            cfg['token'] = secrets.token_urlsafe(32)
        config['admin_token'] = secrets.token_urlsafe(32)
        with open(args.config, 'x', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        os.chmod(args.config, 0o600)
        print('Configuracion creada. Completa tara, calibracion y destinatarios. Protege el archivo.')
        return
    if args.action == 'app-key':
        from app_api import save_config
        config = json.loads(Path(args.config).read_text(encoding='utf-8'))
        config['admin_token'] = secrets.token_urlsafe(32)
        save_config(args.config, config)
        print('Clave de app guardada en admin_token de tu configuracion privada. Reinicia el receptor. No la publiques.')
        return
    if args.action == 'demo':
        config = json.loads(Path(__file__).with_name('config.example.json').read_text())
        config = copy.deepcopy(config)
        cfg = config['devices']['gas-01']
        cfg.update(tare_kg=33, calibration={'zero_raw': 0, 'loaded_raw': 1000000, 'known_kg': 100},
                   recipients={'telegram': ['CHAT_CONFIGURADO_DEMO'], 'email': ['configurado@example.invalid']})
        config['sample_min_seconds'] = 0
        config['offline_seconds'] = 900
        monitor = Monitor(config, ':memory:')
        seq = 0
        for mass in [45, 9, 9, 9, 4.5, 4.5, 4.5, 4.5]:
            seq += 1
            result = monitor.ingest('gas-01', {'boot': 'demo', 'seq': seq, 'raw': (33 + mass) * 10000})
            print(json.dumps(result, ensure_ascii=False))
            monitor.dispatch(False)
        monitor.db.close()
        return
    config = json.loads(Path(args.config).read_text(encoding='utf-8'))
    # Separar el estado de simulacion del estado con mensajes reales.
    db = args.db or ('gas-live.sqlite' if args.live else 'gas-dry.sqlite')
    monitor = Monitor(config, db)
    try:
        serve(monitor, args.port, args.live, args.tls_cert, args.tls_key, args.bind, args.config)
    except KeyboardInterrupt:
        pass
    finally:
        monitor.db.close()


if __name__ == '__main__':
    main()
