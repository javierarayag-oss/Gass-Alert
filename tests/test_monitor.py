import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from gas_monitor import Monitor


class PrototypeTests(unittest.TestCase):
    def setUp(self):
        self.cfg = json.loads(Path(__file__).resolve().parents[1].joinpath('config.example.json').read_text())
        self.cfg['devices']['gas-01'].update(
            token='x' * 40, tare_kg=33,
            calibration={'zero_raw': 0, 'loaded_raw': 1000000, 'known_kg': 100},
            recipients={'telegram': ['12345'], 'email': ['prueba@example.invalid']})
        self.clock = [1000.0]
        self.m = Monitor(self.cfg, ':memory:', lambda: self.clock[0])
        self.seq = 0

    def tearDown(self):
        self.m.db.close()

    def sample(self, gas, advance=60):
        self.clock[0] += advance
        self.seq += 1
        return self.m.ingest('gas-01', {'boot': 'banco', 'seq': self.seq, 'raw': (33 + gas) * 10000})

    def events(self):
        return self.m.db.execute('SELECT * FROM outbox').fetchall()

    def test_nominals_11_15_45(self):
        for size in [11, 15, 45]:
            self.cfg['devices']['gas-01']['nominal_kg'] = size
            result = self.sample(size / 2)
            self.assertAlmostEqual(result['percent'], 50)

    def test_three_samples_and_no_repeats(self):
        for _ in range(2): self.sample(8)
        self.assertEqual(len(self.events()), 0)
        self.sample(8)
        self.assertEqual(len(self.events()), 2)
        for _ in range(6): self.sample(8)
        self.assertEqual(len(self.events()), 2)
        for _ in range(3): self.sample(4)
        self.assertEqual(len(self.events()), 4)

    def test_initial_critical_only_one_alert_per_recipient(self):
        for _ in range(3): self.sample(4)
        self.assertEqual([r['kind'] for r in self.events()], ['low10', 'low10'])

    def test_duplicate_and_rapid_samples_do_not_confirm(self):
        self.sample(8)
        for _ in range(10):
            self.m.ingest('gas-01', {'boot': 'banco', 'seq': self.seq, 'raw': 410000})
        for _ in range(5): self.sample(8, 1)
        self.assertEqual(len(self.events()), 0)

    def test_missing_cylinder_does_not_mean_empty(self):
        for _ in range(3): result = self.sample(-33)
        self.assertIsNone(result['percent'])
        self.assertIn('ausente', result['status'])
        self.assertEqual(len(self.events()), 0)

    def test_pending_calibration_blocks_alerts(self):
        self.cfg['devices']['gas-01']['calibration'] = None
        for _ in range(3): result = self.sample(4)
        self.assertIsNone(result['gas_kg'])
        self.assertEqual(len(self.events()), 0)

    def test_invalid_saturated_and_extra_recipient_payloads(self):
        for raw in [float('nan'), float('inf'), True, 8388607]:
            with self.assertRaises(ValueError):
                self.m.ingest('gas-01', {'boot': 'b', 'seq': 1, 'raw': raw})
        with self.assertRaises(ValueError):
            self.m.ingest('gas-01', {'boot': 'b', 'seq': 1, 'raw': 410000, 'email': 'otro@example.invalid'})

    def test_recipient_revocation_and_retry_independent(self):
        for _ in range(3): self.sample(8)
        calls = []
        def sender(channel, recipient, text):
            calls.append(channel)
            if channel == 'email': raise OSError('simulado')
        self.m.dispatch(True, sender)
        self.assertEqual(calls, ['telegram', 'email'])
        self.cfg['devices']['gas-01']['recipients']['email'] = []
        self.clock[0] += 500
        self.m.dispatch(True, sender)
        self.assertEqual(calls, ['telegram', 'email'])
        self.assertEqual([r['status'] for r in self.events()], ['sent', 'cancelled'])

    def test_no_configured_recipients_means_no_deliveries(self):
        self.cfg['devices']['gas-01']['recipients'] = {'telegram': [], 'email': []}
        for _ in range(3): self.sample(8)
        self.assertEqual(len(self.events()), 0)

    def test_gap_resets_confirmation_and_reports_offline(self):
        self.sample(8)
        self.clock[0] += 1000
        self.m.tick()
        self.assertEqual([r['kind'] for r in self.events()], ['offline', 'offline'])
        self.sample(8)
        self.assertEqual(len(self.events()), 2)
        self.assertTrue(all(r['status'] == 'cancelled' for r in self.events()))

    def test_authorization_is_device_specific(self):
        self.assertTrue(self.m.authorize('gas-01', 'x' * 40))
        self.assertFalse(self.m.authorize('gas-02', 'x' * 40))
        self.assertFalse(self.m.authorize('gas-01', 'equivocado'))

    def test_alert_history_survives_restart(self):
        with tempfile.TemporaryDirectory() as directory:
            path = str(Path(directory) / 'state.sqlite')
            config = copy.deepcopy(self.cfg)
            monitor = Monitor(config, path, lambda: self.clock[0])
            for seq in range(1, 4):
                self.clock[0] += 60
                monitor.ingest('gas-01', {'boot': 'a', 'seq': seq, 'raw': 410000})
            monitor.db.close()
            monitor = Monitor(config, path, lambda: self.clock[0])
            for seq in range(1, 5):
                self.clock[0] += 60
                monitor.ingest('gas-01', {'boot': 'b', 'seq': seq, 'raw': 410000})
            self.assertEqual(monitor.db.execute('SELECT COUNT(*) FROM outbox').fetchone()[0], 2)
            monitor.db.close()


if __name__ == '__main__':
    unittest.main()
