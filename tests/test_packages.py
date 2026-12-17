import os
from pathlib import Path
import tempfile
import threading
import unittest
from fleet.packages import LabPackages, PAYLOAD, proof, valid_package
from fleet.store import Store, Conflict
from fleet.experience import Experience


class PackagePolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.s=Store(Path(self.temp.name)/'db.sqlite')
        for n in ('a','b','c'):self.s.heartbeat(n,True,True,True,packages=True)

    def complete(self,node,result,ok=True):
        j=self.s.claim(node);self.assertTrue(j)
        self.s.complete(node,j['job_id'],j['token'],ok,result)
        return j['action']

    def test_package_bad_canary_restores_previous_state(self):
        self.s.start_rollout(['b','a','c'],'package_bad','package-test')
        for n,v in [('a','absent'),('b','v1'),('c','v2')]:
            self.assertEqual(self.complete(n,proof(v)),'package_probe')
        self.assertEqual(self.complete('b',proof('bad'),False),'package_apply_bad')
        self.assertFalse(self.s.claim('a'));self.assertFalse(self.s.claim('c'))
        self.assertEqual(self.complete('b',proof('v1')),'package_apply_v1')
        r=self.s.snapshot()['rollouts'][0]
        self.assertEqual(r['state'],'rolled_back');self.assertEqual(r['touched'],['b'])
        self.assertEqual(self.s.node_details('b')['latest']['package']['result'],proof('v1'))

    def test_package_rollback_removes_new_install_and_rejects_bad_digest(self):
        self.s.start_rollout(['a','b'],'package_v2','package-test')
        self.complete('a',proof('absent'));self.complete('b',proof('v1'))
        self.complete('a',proof('v2'));self.complete('b',{**proof('v2'),'sha256':'0'*64})
        self.assertEqual(self.complete('a',proof('absent')),'package_apply_absent')
        self.assertEqual(self.complete('b',proof('v1')),'package_apply_v1')
        self.assertEqual(self.s.snapshot()['rollouts'][0]['state'],'rolled_back')

    def test_explicit_opt_in_and_no_direct_mutation(self):
        self.s.heartbeat('c',True,True,True)
        with self.assertRaises(Conflict):self.s.start_rollout(['c'],'package_v1','no-opt-in')
        with self.assertRaises(Conflict):self.s.submit('c','package_probe','no-probe')
        with self.assertRaises(Conflict):self.s.submit('a','package_apply_v2','no-direct')
        self.assertFalse(valid_package({**proof('v1'),'sha256':'0'*64}))
        self.assertFalse(valid_package(proof('bad')))

    def test_remove_single_node(self):
        self.s.start_rollout(['b'],'package_absent','single')
        self.complete('b',proof('v2'))
        self.assertEqual(self.complete('b',proof('absent')),'package_apply_absent')
        self.assertEqual(self.s.snapshot()['rollouts'][0]['state'],'succeeded')
        self.assertFalse(self.s.claim('a'));self.assertFalse(self.s.claim('c'))


@unittest.skipUnless(os.geteuid()!=0 and all(os.access(p,os.X_OK) for p in ('/usr/bin/dpkg','/usr/bin/dpkg-query','/usr/bin/dpkg-deb')), 'requires unprivileged Debian package tools')
class RealPackageTests(unittest.TestCase):
    def test_actual_dpkg_lifecycle_and_private_database(self):
        with tempfile.TemporaryDirectory() as t:
            before=Path('/var/lib/dpkg/status').stat().st_mtime_ns
            p=LabPackages(t)
            self.assertEqual(p.probe(),proof('absent'))
            for v in ('v1','v2','bad','v1'):
                self.assertEqual(p.apply(v),proof(v))
            self.assertEqual(LabPackages(t).probe(),proof('v1'))
            self.assertEqual(p.apply('absent'),proof('absent'))
            self.assertFalse((p.root/PAYLOAD).exists())
            self.assertEqual(Path('/var/lib/dpkg/status').stat().st_mtime_ns,before)
            self.assertIn('install fleet-maintenance-demo',p.log.read_text())

    def test_tampered_payload_and_symlink_refused(self):
        with tempfile.TemporaryDirectory() as t:
            p=LabPackages(t);p.apply('v1')
            (p.root/PAYLOAD).write_text('tampered')
            self.assertFalse(p.probe()['healthy'])
            (p.root/PAYLOAD).unlink();(p.root/PAYLOAD).symlink_to('/etc/passwd')
            with self.assertRaises(RuntimeError):p.apply('v2')


class MaintenanceTests(unittest.TestCase):
    def test_invalid_delay_and_cancel_before_start(self):
        class Observed(Experience):
            def _preflight(self):pass
            def _observe_fleet(self):return {}
            def _rollout(self,*args):raise AssertionError('must not mutate')
        exp=Observed(None,2);self.addCleanup(exp.close)
        for delay in (-1,True,2,300,'10'):
            with self.assertRaises(ValueError):exp.launch_plan({'kind':'change','nodes':['node-01'],'target':'v1','delay_s':delay})
        rid=exp.launch_plan({'kind':'change','nodes':['node-01'],'target':'v1','delay_s':10})
        for _ in range(200):
            if exp.state()['current']['gate']:break
            threading.Event().wait(.01)
        exp.continue_run(rid)
        for _ in range(200):
            if exp.state()['current'].get('maintenance_waiting'):break
            threading.Event().wait(.01)
        exp.reject_plan(rid);exp.worker.join(2)
        state=exp.state()['current'];self.assertEqual(state['state'],'failed')
        self.assertIn('Maintenance cancelled before start',state['steps'][-1]['detail'])
