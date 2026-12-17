import tempfile
import unittest
from pathlib import Path
from fleet.store import Store, Conflict
from fleet.metrics import exposition, percentile


class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'fleet.sqlite';self.now=1000.0
        self.s=Store(self.path, clock=lambda:self.now)
        self.beat(True)

    def beat(self, health, delta=.25):
        self.now+=delta;self.s.heartbeat('node-01',True,True,health=health)

    def state(self):return self.s.snapshot()['monitor'][0]
    def recoveries(self):return [j for j in self.s.snapshot()['jobs'] if j['action']=='demo_recover']

    def complete(self, ok):
        j=self.s.claim('node-01');self.assertEqual(j['action'],'demo_recover')
        self.s.complete('node-01',j['job_id'],j['token'],ok,{'healthy':ok})

    def test_debounce_and_probe_verified_resolution(self):
        self.beat(False);self.assertEqual(self.state()['state'],'suspect');self.assertFalse(self.recoveries())
        self.beat(True);self.assertFalse(self.recoveries())
        self.beat(False);self.beat(False);self.assertEqual(len(self.recoveries()),1)
        self.complete(True);self.beat(True);self.assertEqual(self.state()['state'],'verifying')
        self.beat(True);self.assertEqual(self.state()['state'],'healthy');self.assertIsNone(self.state()['incident_started'])
        self.assertGreater(self.state()['last_recovery_ms'],0)

    def test_recovery_cap_persists_after_restart(self):
        self.beat(False);self.beat(False);self.complete(False)
        self.beat(False);self.assertEqual(self.state()['state'],'cooldown')
        self.beat(False,2);self.complete(False)
        self.s=Store(self.path,clock=lambda:self.now)
        for _ in range(20):self.beat(False,1)
        self.assertEqual(len(self.recoveries()),2);self.assertEqual(self.state()['state'],'needs_attention')
        self.beat(False,61);self.beat(False)
        self.assertEqual(len(self.recoveries()),2)

    def test_rate_limit_survives_flapping(self):
        for _ in range(2):
            self.beat(False);self.beat(False);self.complete(True);self.beat(True);self.beat(True)
        self.beat(False);self.beat(False);self.assertEqual(self.state()['state'],'rate_limited')
        self.assertEqual(len(self.recoveries()),2)

    def test_stale_is_unknown_and_resets_debounce(self):
        self.beat(False);self.now+=6
        self.assertEqual(self.state()['state'],'unknown');self.assertIsNone(self.state()['healthy'])
        self.beat(False);self.assertFalse(self.recoveries());self.beat(False);self.assertEqual(len(self.recoveries()),1)

    def test_pending_operator_work_defers(self):
        j=self.s.submit('node-01','inventory','read1')
        self.beat(False);self.beat(False);self.assertEqual(self.state()['state'],'deferred');self.assertFalse(self.recoveries())
        claim=self.s.claim('node-01');self.assertEqual(claim['job_id'],j)
        self.s.complete('node-01',j,claim['token'],True,{})
        self.beat(False);self.assertEqual(len(self.recoveries()),1)

    def test_legacy_completion_does_not_trigger_monitor(self):
        j=self.s.submit('node-01','demo_fail','fault')
        claim=self.s.claim('node-01');self.s.complete('node-01',j,claim['token'],True,{'healthy':False})
        self.assertFalse(self.recoveries());self.beat(False);self.beat(False);self.assertEqual(len(self.recoveries()),1)
        with self.assertRaises(Conflict):self.s.submit('node-01','demo_recover','monitor-test')

    def test_opt_out_and_validation(self):
        with self.assertRaises(ValueError):self.s.heartbeat('node-02',False,False,health=False)
        self.s.heartbeat('node-01',True,False)
        self.assertEqual(self.state()['state'],'disabled');self.assertFalse(self.recoveries())

    def test_metrics_no_identifiers_and_unknown(self):
        self.now+=6
        result=exposition(self.s.snapshot())
        self.assertIn(b'fleet_nodes_online 0\n',result)
        self.assertIn(b'fleet_demo_monitors_unknown 1\n',result)
        self.assertNotIn(b'node-01',result)
        self.assertNotIn(b'fleet_recent_successful_job_duration_p95_seconds',result)
        self.assertEqual(percentile([1,2,3,4,5],.95),5)
