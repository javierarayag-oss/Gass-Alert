import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gas_monitor import Monitor
from app_api import AppApi, save_config


class AppApiTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads(Path(__file__).resolve().parents[1].joinpath('config.example.json').read_text())
        self.config['admin_token'] = 'owner_' + 'a' * 40
        self.config['devices']['gas-01']['token'] = 'sensor_' + 'b' * 40
        self.m = Monitor(self.config, ':memory:', lambda: 2000)
        self.saved = []
        self.api = AppApi(self.m, lambda cfg: self.saved.append(copy.deepcopy(cfg)), False)

    def tearDown(self): self.m.db.close()

    def call(self, method='GET', path='/api/v1/devices', body=None, token=None):
        return self.api.handle(method, path, token or self.config['admin_token'], body)

    def test_read_has_no_secrets_and_unread_is_not_zero(self):
        status, data = self.call()
        self.assertEqual(status, 200)
        self.assertTrue(data['devices'][0]['stale'])
        self.assertIsNone(data['devices'][0]['gas_kg'])
        self.assertIsNone(data['devices'][0]['last_seen'])
        self.assertNotIn(self.config['admin_token'], json.dumps(data))
        self.assertNotIn(self.config['devices']['gas-01']['token'], json.dumps(data))
        self.assertEqual(data['delivery_mode'], 'dry-run')

    def test_sensor_key_cannot_read_or_edit_admin(self):
        key = self.config['devices']['gas-01']['token']
        self.assertEqual(self.call(token=key)[0], 401)
        self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/settings', {}, key)[0], 401)
        self.assertEqual(self.call(token='clave-inválida')[0], 401)

    def test_save_only_configured_recipients_and_revision(self):
        body = {'revision': 0, 'name': 'Mi casa', 'recipients': {'email': ['yo@example.invalid'], 'telegram': ['12345']}}
        status, data = self.call('POST', '/api/v1/devices/gas-01/settings', body)
        self.assertEqual(status, 200)
        self.assertEqual(data['revision'], 1)
        self.assertEqual(self.saved[0]['devices']['gas-01']['recipients'], body['recipients'])
        self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/settings', body)[0], 409)

    def test_unexpected_fields_and_invalid_recipient(self):
        body = {'revision': 0, 'name': 'Mi casa', 'recipients': {'email': ['x\nBcc: other@example.invalid'], 'telegram': []}}
        self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/settings', body)[0], 400)
        body['recipients'] = {'email': [], 'telegram': ['@someone']}
        self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/settings', body)[0], 400)
        body['token'] = 'change-sensor'
        self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/settings', body)[0], 400)
        self.assertEqual(self.saved, [])

    def test_replace_resets_readings_and_rearms_cycle(self):
        old = self.config['devices']['gas-01']['cycle']
        self.m.db.execute("UPDATE state SET percent=10,gas=4.5,seq=1 WHERE device='gas-01'")
        status, data = self.call('POST', '/api/v1/devices/gas-01/replace', {'revision': 0, 'nominal_kg': 11, 'tare_kg': 13.2})
        self.assertEqual(status, 200)
        d = data['devices'][0]
        self.assertEqual(d['nominal_kg'], 11)
        self.assertNotEqual(d['cycle'], old)
        self.assertIsNone(d['percent'])
        self.assertEqual(d['tare_kg'], 13.2)

    def test_invalid_tare_does_not_change_config(self):
        for tare in [None, -1, float('nan'), float('inf'), True]:
            self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/replace', {'revision': 0, 'nominal_kg': 45, 'tare_kg': tare})[0], 400)
        self.assertEqual(self.saved, [])

    def test_write_failure_preserves_configuration(self):
        def fail(_): raise OSError('disk test')
        self.api.persist = fail
        before = copy.deepcopy(self.m.config)
        self.assertEqual(self.call('POST', '/api/v1/devices/gas-01/settings', {'revision': 0, 'name': 'New', 'recipients': {'email': [], 'telegram': []}})[0], 503)
        self.assertEqual(before, self.m.config)

    def test_recipient_revoked_immediately_cancels_retry(self):
        cfg = self.m.config['devices']['gas-01']
        cfg['recipients'] = {'email': ['old@example.invalid'], 'telegram': []}
        self.m.queue('gas-01', 'low20', 'test')
        status, _ = self.call('POST', '/api/v1/devices/gas-01/settings', {'revision': 0, 'name': 'Casa', 'recipients': {'email': [], 'telegram': []}})
        self.assertEqual(status, 200)
        self.assertEqual(self.m.db.execute('SELECT status FROM outbox').fetchone()[0], 'cancelled')

    def test_add_max_five_unique_devices(self):
        for i in range(2, 6):
            status, _ = self.call('POST', '/api/v1/devices', {'revision': i - 2, 'id': f'gas-0{i}', 'name': f'Casa {i}', 'nominal_kg': 45, 'tare_kg': 33})
            self.assertEqual(status, 200)
        self.assertEqual(self.call('POST', '/api/v1/devices', {'revision': 4, 'id': 'gas-06', 'name': 'Six', 'nominal_kg': 45, 'tare_kg': 33})[0], 400)
        self.assertEqual(len(self.config['devices']), 5)

    def test_config_save_is_private_and_valid_json(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'config.json'
            save_config(path, self.config)
            self.assertEqual(json.loads(path.read_text()), self.config)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)


if __name__ == '__main__': unittest.main()
