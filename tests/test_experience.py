import http.client
import json
import threading
import unittest
from fleet.dashboard import start_dashboard
from fleet.experience import Experience, ScenarioRejected, MAX_RUNS


class EmptyController:
    def call(self, method, data=None, timeout=2):
        return {'nodes': [], 'jobs': [], 'audit': [], 'rollouts': [], 'monitor': [], 'counts': {}, 'database': 'sqlite'}


class BlockingExperience(Experience):
    def _preflight(self):
        self.cancel.wait(2)
        self._check_cancel()


class ExperienceTests(unittest.TestCase):
    def test_scope_serialization_and_cooldown(self):
        x=BlockingExperience(EmptyController(),2)
        self.addCleanup(x.close)
        with self.assertRaises(ValueError):x.launch('recovery',True)
        with self.assertRaises(ValueError):x.launch('inventory','true')
        for value in ('shell','demo_fail',None,{},['inventory']):
            with self.assertRaises(ValueError):x.launch(value)
        self.assertTrue(x.authorized(x.token));self.assertFalse(x.authorized('invalid'));self.assertFalse(x.authorized('\u05d0'))
        x.launch('recovery')
        with self.assertRaises(ScenarioRejected):x.launch('deploy')
        self.assertGreater(x.state()['recovery_wait_s'],0)
        self.assertEqual(x.state()['runs_remaining'],MAX_RUNS-1)
        self.assertEqual(x.state()['current']['state'],'running')
        x.close()
        self.assertEqual(x.state()['current']['state'],'failed')
        with self.assertRaises(ScenarioRejected):x.launch('inventory')

    def test_fail_closed_if_nodes_not_online(self):
        x=Experience(EmptyController(),2)
        self.addCleanup(x.close)
        x.launch('deploy');x.worker.join(2)
        state=x.state()['current']
        self.assertEqual(state['state'],'failed')
        self.assertIsNone(state['evidence'])
        self.assertIn('online',state['steps'][-1]['detail'])

    def test_local_http_session_and_origin_boundary(self):
        x=BlockingExperience(EmptyController(),2);self.addCleanup(x.close)
        server=start_dashboard(x.client,0,experience=x)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        self.addCleanup(thread.join,2);self.addCleanup(server.server_close);self.addCleanup(server.shutdown)
        host='127.0.0.1:'+str(server.server_port)
        valid={'Origin':'http://'+host,'X-Fleet-Session':x.token,'Content-Type':'application/json'}
        def req(method,path,body=None,headers=None):
            c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=3)
            try:
                c.request(method,path,body=body,headers=headers or {})
                r=c.getresponse();return r.status,r.read()
            finally:c.close()
        self.assertEqual(req('GET','/')[0],200)
        self.assertEqual(req('GET','/experience/state')[0],403)
        self.assertEqual(req('GET','/experience/node/node-02')[0],403)
        self.assertEqual(req('GET','/experience/node/node-03',headers=valid)[0],404)
        self.assertEqual(req('GET','/experience/node/node-02',headers=valid)[0],200)
        self.assertEqual(req('GET','/experience/state',headers={'X-Fleet-Session':x.token})[0],200)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"inventory"}')[0],403)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"inventory"}',{**valid,'Origin':'https://evil.example'})[0],403)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"inventory"}',{**valid,'Host':'evil.example','Origin':'http://evil.example'})[0],403)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"inventory","node":"other"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"shell"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/run',b'not json',valid)[0],400)
        self.assertEqual(req('POST','/experience/run',b'x'*513,valid)[0],400)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"inventory"}',{**valid,'Content-Type':'text/plain'})[0],400)
        self.assertEqual(req('POST','/snapshot',b'{}',valid)[0],404)
        self.assertEqual(req('POST','/experience/continue',b'{"run_id":"wrong"}',valid)[0],409)
        self.assertEqual(req('POST','/experience/continue',b'{"run_id":"wrong"}')[0],403)
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"deploy","guided":true}',valid)[0],400)
        self.assertEqual(req('POST','/experience/task',b'{"node":"node-01","action":"inventory"}')[0],403)
        self.assertEqual(req('POST','/experience/task',b'{"node":"other","action":"inventory"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/task',b'{"node":"node-01","action":"shell"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/task',b'{"node":"node-01","action":"disk","path":"/"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/task',b'{"node":"node-01","action":"terminal_kernel;id"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/task',b'{"node":"node-01","action":"terminal_kernel","command":"cat /etc/shadow"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/plan',b'{"kind":"diagnostics","nodes":["node-01"],"template":"shell"}',valid)[0],400)
        self.assertEqual(req('POST','/experience/plan',b'{"kind":"diagnostics","nodes":["node-01"],"template":"system"}')[0],403)
        status,body=req('POST','/experience/run',b'{"scenario":"inventory"}',valid)
        self.assertEqual(status,202);self.assertIn('run_id',json.loads(body))
        self.assertEqual(req('POST','/experience/run',b'{"scenario":"deploy"}',valid)[0],409)
        self.assertEqual(req('POST','/experience/task',b'{"node":"node-01","action":"inventory"}',valid)[0],409)
        self.assertEqual(x.count,1)
        x.close()

    def test_recovery_cooldown_is_per_node(self):
        x=Experience(EmptyController(),2);self.addCleanup(x.close)
        x.launch_task('node-02','recovery');x.worker.join(2)
        self.assertGreater(x.state()['recovery_wait_by_node']['node-02'],0)
        self.assertEqual(x.state()['recovery_wait_s'],0)
        with self.assertRaises(ScenarioRejected):x.launch_task('node-02','recovery')
        x.launch('recovery');x.worker.join(2)
        self.assertGreater(x.state()['recovery_wait_s'],0)

    def test_node_task_rejects_outside_scope_and_offline(self):
        x=Experience(EmptyController(),2);self.addCleanup(x.close)
        for node,action in (("node-03","disk"),("node-01","demo_fail"),([],"inventory"),("node-01",{})):
            with self.assertRaises(ValueError):x.launch_task(node,action)
        x.launch_task("node-02","inventory");x.worker.join(2)
        self.assertEqual(x.state()["current"]["state"],"failed")
        self.assertEqual(x.state()["current"]["target_node"],"node-02")

    def test_work_order_scope_validation(self):
        x=BlockingExperience(EmptyController(),4);self.addCleanup(x.close)
        for bad in ({'kind':'change','nodes':[],'target':'v2'},
                    {'kind':'change','nodes':['node-02','node-02'],'target':'v2'},
                    {'kind':'change','nodes':['host'],'target':'v2'},
                    {'kind':'change','nodes':['node-02'],'target':'apt install foo'},
                    {'kind':'change','nodes':['node-02'],'target':['v2']},
                    {'kind':'incident','node':'host'},
                    {'kind':'change','nodes':['node-02'],'target':'v2','path':'/etc'}):
            with self.assertRaises(ValueError):x.launch_plan(bad)
        x.launch_plan({'kind':'change','nodes':['node-02'],'target':'config_responsive'})
        self.assertEqual(x.state()['current']['plan']['nodes'],['node-02'])
        with self.assertRaises(ScenarioRejected):x.continue_run(x.state()['current']['id'])
        with self.assertRaises(ScenarioRejected):x.reject_plan(x.state()['current']['id'])

    def test_work_order_rejection_sends_no_mutation(self):
        class Observed(Experience):
            def _preflight(self):pass
            def _observe_fleet(self):return {}
            def _rollout(self,*args):raise AssertionError('must not mutate')
        x=Observed(EmptyController(),2);self.addCleanup(x.close)
        rid=x.launch_plan({'kind':'change','nodes':['node-02'],'target':'v1'})
        for _ in range(100):
            if x.state()['current']['gate']:break
            threading.Event().wait(.01)
        self.assertEqual(x.state()['current']['gate'],'change_review')
        x.reject_plan(rid);x.worker.join(2)
        r=x.state()['current']
        self.assertEqual(r['review_decision'],'rejected')
        self.assertIn('only read-only',r['steps'][-1]['detail'])
