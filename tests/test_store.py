"""Deterministic scheduling tests, including restart and lease fencing."""
import tempfile
import unittest
from unittest.mock import Mock
from fleet.packages import proof
from pathlib import Path
from fleet.store import Store, Conflict, Missing, LEASE_SECONDS, MAX_ATTEMPTS


class StoreTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / 'fleet.sqlite'
        self.now = 1000.0
        self.s = Store(self.path, clock=lambda: self.now)
        self.s.heartbeat('a', True, True)
        self.s.heartbeat('b', False, False)

    def test_node_measurements_survive_busy_fleet_window(self):
        self.s.heartbeat('a', True, True, deployment=True)
        old = {}
        for action,result in [('inventory',{'os':'linux','logical_cpus':2}),('disk',{'total_bytes':10,'available_bytes':5}),('demo_health',{'healthy':True}),('release_probe',{'version':'v1','healthy':True,'sha256':'a'*64})]:
            self.now += 1
            jid=self.s.submit('a',action,'initial-'+action)
            lease=self.s.claim('a')
            self.s.complete('a',jid,lease['token'],True,result)
            old[action]=jid
        for i in range(55):
            self.now += 1
            jid=self.s.submit('b','disk',f'busy-{i}')
            lease=self.s.claim('b')
            self.s.complete('b',jid,lease['token'],True,{'total_bytes':10,'available_bytes':3})
        snap=self.s.snapshot()
        self.assertEqual(len(snap['jobs']),50)
        self.assertFalse(any(j['node']=='a' for j in snap['jobs']))
        self.assertEqual(snap['nodes'][0]['release_observation']['version'],'v1')
        nd=self.s.node_details('a')
        self.assertEqual(nd['counts'],{'succeeded':4})
        self.assertEqual({j['id'] for j in nd['jobs']},set(old.values()))
        self.assertEqual(nd['latest']['release']['id'],old['release_probe'])
        for action in ('inventory','disk','demo_health'):
            self.assertEqual(nd['latest'][action]['id'],old[action])
        self.assertTrue(all(e['node']=='a' for e in nd['audit']))
        self.assertTrue(all('token' not in j and 'lease_until' not in j for j in nd['jobs']))
        self.assertEqual(len(self.s.node_details('b')['jobs']),16)
        self.assertEqual(len(self.s.node_details('b')['audit']),24)
        with self.assertRaises(Missing):self.s.node_details('missing')
        with self.assertRaises(Conflict):self.s.submit('b','release_probe','not-enabled')
        with self.assertRaises(Conflict):self.s.submit('a','release_install_v2','not-allowed')

    def test_package_read_model_after_enrollment(self):
        self.s.heartbeat('a', True, True, deployment=True, packages=True)
        self.assertIsNone(self.s.snapshot()['nodes'][0]['package_observation'])
        self.assertIsNone(self.s.node_details('a')['latest']['package'])
        jid=self.s.submit('a','package_probe','package-first')
        lease=self.s.claim('a')
        self.s.complete('a',jid,lease['token'],True,proof('v1'))
        self.assertEqual(self.s.snapshot()['nodes'][0]['package_observation']['version'],'1.0-1')
        self.assertEqual(self.s.node_details('a')['latest']['package']['id'],jid)
        self.assertIsNone(self.s.node_details('b')['latest']['package'])

    def test_package_query_uses_only_postgres_parameter_placeholders(self):
        # Exercise the actual PostgreSQL translation path without a daemon.
        # Direct PostgreSQL integration remains a separate mandatory gate.
        pg=Store.__new__(Store);pg.dsn='test-only'
        cursor=Mock();cursor.execute.return_value.fetchone.return_value=None
        self.assertIsNone(pg._latest_package(cursor,'a'))
        sql,params=cursor.execute.call_args.args
        self.assertEqual(params,('a',))
        self.assertEqual(sql.count('%s'),1)
        self.assertNotIn('%',sql.replace('%s',''))
        self.assertNotIn('LIKE',sql)
        for action in ('package_probe','package_apply_v1','package_apply_v2','package_apply_bad','package_apply_absent'):
            self.assertIn("'"+action+"'",sql)

    def test_persistent_idempotency_and_conflicting_request(self):
        jid = self.s.submit('a', 'inventory', 'request-one')
        restored = Store(self.path, clock=lambda: self.now)
        self.assertEqual(jid, restored.submit('a', 'inventory', 'request-one'))
        with self.assertRaises(Conflict):
            restored.submit('a', 'disk', 'request-one')
        snap=restored.snapshot()
        self.assertEqual(len(snap['jobs']), 1)
        self.assertEqual([e['job'] for e in snap['audit'] if e['event']=='duplicate_request'],[jid])

    def test_fenced_retry_and_cross_node_isolation(self):
        jid = self.s.submit('a', 'inventory', 'req')
        self.assertEqual(self.s.claim('b'), {})
        first = self.s.claim('a')
        self.assertEqual(first['job_id'], jid)
        self.assertEqual(self.s.claim('a'), {})
        self.now += LEASE_SECONDS + 1
        second = self.s.claim('a')
        self.assertEqual(second['attempt'], 2)
        self.assertNotEqual(first['token'], second['token'])
        for node, token in [('a', first['token']), ('b', second['token'])]:
            with self.assertRaises(Conflict):
                self.s.complete(node, jid, token, True, {})
        self.s.complete('a', jid, second['token'], True, {'ok': True})
        self.s.complete('a', jid, second['token'], True, {'ok': True})
        snap = self.s.snapshot()
        self.assertEqual(snap['counts'], {'succeeded': 1})
        self.assertEqual(sum(e['event']=='succeeded' for e in snap['audit']), 1)

    def test_bounded_retry(self):
        jid = self.s.submit('a', 'disk', 'bounded')
        for i in range(MAX_ATTEMPTS):
            self.assertEqual(self.s.claim('a')['attempt'], i+1)
            self.now += LEASE_SECONDS + 1
        self.assertEqual(self.s.claim('a'), {})
        self.assertEqual(self.s.snapshot()['jobs'][0]['id'], jid)
        self.assertEqual(self.s.snapshot()['counts'], {'failed': 1})

    def test_policy_and_unknown_node(self):
        with self.assertRaises(Missing):
            self.s.submit('missing', 'inventory', 'x')
        with self.assertRaises(Conflict):
            self.s.submit('a', 'shell', 'x')
        with self.assertRaises(Conflict):
            self.s.submit('b', 'demo_fail', 'x')
        self.assertEqual(self.s.snapshot()['jobs'], [])

    def test_recovery_policy_atomic_and_idempotent(self):
        jid = self.s.submit('a', 'demo_fail', 'f')
        lease = self.s.claim('a')
        for _ in range(2):
            self.s.complete('a', jid, lease['token'], True, {'healthy': False})
        snapshot = self.s.snapshot()
        self.assertEqual(snapshot['counts'], {'queued': 1, 'succeeded': 1})
        self.assertEqual(self.s.claim('a')['action'], 'demo_recover')
        self.assertEqual(sum(e['event']=='auto_recovery_requested' for e in snapshot['audit']),1)

    def test_offline_state_is_measured(self):
        self.assertTrue(self.s.snapshot()['nodes'][0]['online'])
        self.now += 6
        self.assertFalse(self.s.snapshot()['nodes'][0]['online'])

    def test_queue_bound(self):
        for n in range(50):
            self.s.submit('a', 'disk', 'queue'+str(n))
        with self.assertRaises(Conflict):
            self.s.submit('a', 'disk', 'overflow')


if __name__ == '__main__':
    unittest.main()
