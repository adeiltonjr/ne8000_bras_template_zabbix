import collections
import pathlib
import runpy
import sys
import types
import unittest

# No credentials, database or network needed for these tests.
sys.modules['probe'] = types.SimpleNamespace(sql=lambda q: '', walk=lambda o: '', HOST_ID=1)
m = runpy.run_path(str(pathlib.Path(__file__).parents[1] / 'scripts/vlan-monitor.py'))
collect = m['collect']
g = collect.__globals__

class CollectorTests(unittest.TestCase):
    def test_simple_and_qinq_counts(self):
        g['totals'] = lambda: {'PPPoE': 2, 'IPoE': 1}
        def walk(oid):
            vals = [539, (99 << 16) | 400, (99 << 16) | 406] if oid.endswith('15.1.11') else [7, 7, 12]
            return '\n'.join(f'.{oid}.{i} = INTEGER: {v}' for i, v in enumerate(vals))
        g['walk'] = walk
        self.assertEqual(collect(), {'539:PPPoE': 1, '99:PPPoE': 1, '99:IPoE': 1})

    def test_invalid_encoding_rejected(self):
        g['totals'] = lambda: {'PPPoE': 1, 'IPoE': 0}
        g['walk'] = lambda oid: f'.{oid}.0 = INTEGER: ' + ('999999999' if oid.endswith('15.1.11') else '7')
        with self.assertRaisesRegex(RuntimeError, 'encoding'):
            collect()

    def test_drop_requires_recovery(self):
        state = {}
        advance = m['advance']
        for t in [1000, 1060, 1120]:
            state, p = advance(state, {'600:PPPoE': 2000}, t)
        for t in [1180, 1240, 1300]:
            state, p = advance(state, {'600:PPPoE': 1000}, t)
        self.assertEqual(p['alarm_count'], 1)
        for t in [1360, 1420, 1480]:
            state, p = advance(state, {'600:PPPoE': 1000}, t)
        self.assertEqual(p['alarm_count'], 1)
        for t in [1540, 1600, 1660]:
            state, p = advance(state, {'600:PPPoE': 1900}, t)
        self.assertEqual(p['alarm_count'], 1)
        state, p = advance(state, {'600:PPPoE': 1900}, 1720)
        self.assertEqual(p['alarm_count'], 0)

if __name__ == '__main__':
    unittest.main()
