import tempfile
import unittest
from pathlib import Path
from fleet.store import Store, Conflict
from fleet.rollout import QUEUE_TIMEOUT


def proof(version):
    return {'version': version, 'healthy': True, 'sha256': {'v1':'1','v2':'2','bad':'3'}[version]*64}


class RolloutTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/'db.sqlite'
        self.now=1000
        self.s=Store(self.path,clock=lambda:self.now)
        self.nodes=['a','b','c','d']
        for n in self.nodes:self.s.heartbeat(n,False,False,True)

    def start(self,target='v2'):
        return self.s.start_rollout(self.nodes,target,'request')

    def r(self):
        return self.s.snapshot()['rollouts'][0]

    def complete(self,node,result,ok=True):
        j=self.s.claim(node);self.assertTrue(j)
        self.s.complete(node,j['job_id'],j['token'],ok,result)
        return j['action']

    def baseline(self):
        for n in self.nodes:self.assertEqual(self.complete(n,proof('v1')),'release_probe')

    def test_canary_then_batches_and_persistence(self):
        rid=self.start();self.assertEqual(rid,self.start())
        self.baseline()
        self.s=Store(self.path,clock=lambda:self.now)
        self.assertEqual(self.s.claim('b'),{})
        self.assertEqual(self.complete('a',proof('v2')),'release_install_v2')
        self.assertEqual(self.s.claim('d'),{})
        self.complete('b',proof('v2'));self.complete('c',proof('v2'))
        self.complete('d',proof('v2'))
        self.assertEqual(self.r()['state'],'succeeded')

    def test_bad_canary_restores_exact_digest(self):
        self.start('bad');self.baseline()
        self.complete('a',{'healthy':False,'version':'bad'},False)
        self.assertEqual(self.r()['state'],'rolling_back')
        self.assertEqual(self.s.claim('b'),{})
        self.assertEqual(self.complete('a',proof('v1')),'release_install_v1')
        self.assertEqual(self.r()['state'],'rolled_back')
        self.assertEqual(self.r()['touched'],['a'])

    def test_later_wave_failure_rolls_back_all_touched(self):
        self.start();self.baseline();self.complete('a',proof('v2'))
        self.complete('b',proof('v2'));self.complete('c',{},False)
        self.assertEqual(self.s.claim('d'),{})
        for n in ['a','b','c']:self.complete(n,proof('v1'))
        self.assertEqual(self.r()['state'],'rolled_back')
        self.assertEqual(self.r()['touched'],['a','b','c'])

    def test_rollback_wrong_digest_fails_closed(self):
        self.start('bad');self.baseline();self.complete('a',{},False)
        p=proof('v1');p['sha256']='0'*64
        self.complete('a',p)
        self.assertEqual(self.r()['state'],'rollback_failed')

    def test_offline_preflight_timeout(self):
        self.start();self.now+=QUEUE_TIMEOUT+1
        self.assertEqual(self.r()['state'],'preflight_failed')
        self.assertEqual(self.r()['touched'],[])

    def test_policy(self):
        self.s.heartbeat('d',False,False,False)
        with self.assertRaises(Conflict):self.start()
        self.s.heartbeat('d',False,False,True);self.start()
        with self.assertRaises(Conflict):self.s.start_rollout(self.nodes,'bad','new')
        with self.assertRaises(Conflict):self.s.submit('a','disk','manual')
        with self.assertRaises(Conflict):self.s.submit('a','release_install_bad','manual')

    def test_single_machine_downgrade(self):
        self.s.start_rollout(['c'],'v1','single')
        self.assertEqual(self.complete('c',proof('v2')),'release_probe')
        self.assertEqual(self.s.claim('a'),{})
        self.assertEqual(self.complete('c',proof('v1')),'release_install_v1')
        self.assertEqual(self.r()['touched'],['c'])
        self.assertEqual(self.r()['state'],'succeeded')

    def test_configuration_scope_and_exact_rollback(self):
        from fleet.config_policy import config_proof
        for node in self.nodes:self.s.heartbeat(node,True,True,True)
        self.s.start_rollout(['b','c'],'config_responsive','config-change')
        with self.assertRaises(Conflict):self.s.submit('a','demo_config_apply_responsive','direct')
        self.assertEqual(self.complete('b',config_proof('standard')),'demo_config_probe')
        self.assertEqual(self.complete('c',config_proof('conservative')),'demo_config_probe')
        self.assertEqual(self.s.claim('c'),{})
        self.assertEqual(self.complete('b',config_proof('responsive')),'demo_config_apply_responsive')
        self.assertEqual(self.complete('c',{},False),'demo_config_apply_responsive')
        self.assertEqual(self.s.claim('a'),{})
        self.assertEqual(self.complete('b',config_proof('standard')),'demo_config_apply_standard')
        self.assertEqual(self.complete('c',config_proof('conservative')),'demo_config_apply_conservative')
        self.assertEqual(self.r()['state'],'rolled_back')
        self.assertEqual(self.r()['touched'],['b','c'])

    def test_configuration_probe_is_restricted_and_bad_readback_fails(self):
        from fleet.config_policy import config_proof
        with self.assertRaises(Conflict):self.s.start_rollout(['a'],'config_standard','disabled')
        with self.assertRaises(Conflict):self.s.submit('a','demo_config_probe','disabled-probe')
        self.s.heartbeat('a',True,True,True)
        self.s.start_rollout(['a'],'config_responsive','changed')
        self.complete('a',config_proof('standard'))
        wrong=config_proof('responsive');wrong['read_timeout_ms']=9999
        self.complete('a',wrong)
        self.assertEqual(self.r()['state'],'rolling_back')
        self.complete('a',config_proof('standard'))
        self.assertEqual(self.r()['state'],'rolled_back')
