import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from fleet import diagnostics
from fleet.store import Store, Conflict
from fleet.experience import Experience


class DiagnosticsTests(unittest.TestCase):
    def test_commands_are_fixed_and_no_shell(self):
        with patch('fleet.diagnostics.fixed', return_value='Linux test') as fixed:
            self.assertEqual(diagnostics.execute('diag_kernel')['output'],'Linux test')
            fixed.assert_called_once_with(['/usr/bin/uname','-srmo'])
        with self.assertRaises(ValueError):
            diagnostics.execute('uname -a; cat /etc/shadow')
        for command in ('diag_kernel','diag_filesystem','diag_processes'):
            result=diagnostics.execute(command)
            self.assertTrue(result['output'])
        procs=diagnostics.execute('diag_processes')['processes']
        self.assertEqual([p['role'] for p in procs],['agent'])

    def test_package_inventory_is_bounded_and_reports_real_count(self):
        lines='\n'.join(f'ii \tpackage-{i:03}\t1.0' for i in range(91))+'\nrc \tremoved\t2.0'
        with patch('fleet.diagnostics.Path.is_file',return_value=True),patch('fleet.diagnostics.fixed',return_value=lines):
            res=diagnostics.execute('diag_packages')
        self.assertEqual(res['total_installed'],91)
        self.assertGreater(res['shown'],0)
        self.assertLessEqual(res['shown'],60)
        self.assertEqual(len(res['packages']),res['shown'])
        self.assertLessEqual(len(json.dumps(res,allow_nan=False)),1800)
        self.assertNotIn('removed',res['output'])
        with patch('fleet.diagnostics.Path.is_file',return_value=False):
            self.assertFalse(diagnostics.execute('diag_packages')['available'])

    def test_diagnostic_result_persisted_for_correct_node(self):
        with tempfile.TemporaryDirectory() as d:
            s=Store(Path(d)/'db.sqlite')
            for n in ('node-01','node-02'):s.heartbeat(n,True,True)
            jid=s.submit('node-02','diag_kernel','one')
            self.assertEqual(s.claim('node-01'),{})
            claim=s.claim('node-02');self.assertEqual(claim['job_id'],jid)
            s.complete('node-02',jid,claim['token'],True,{'command':'uname -srmo','output':'Linux test'})
            for i in range(17):
                j=s.submit('node-02','inventory','other'+str(i));c=s.claim('node-02');s.complete('node-02',j,c['token'],True,{})
            self.assertEqual(s.node_details('node-02')['latest']['diag_kernel']['id'],jid)
            self.assertIsNone(s.node_details('node-01')['latest']['diag_kernel'])
            with self.assertRaises(Conflict):s.submit('node-02','shell','bad')

    def test_runbook_and_console_reject_arbitrary_scope_or_command(self):
        class Unavailable:
            def call(self,*a,**kw):return {'nodes':[],'jobs':[],'rollouts':[],'audit':[],'counts':{}}
        exp=Experience(Unavailable(),2)
        self.addCleanup(exp.close)
        for plan in ({'kind':'diagnostics','nodes':['node-03'],'template':'system'},
                     {'kind':'diagnostics','nodes':['node-01','node-01'],'template':'system'},
                     {'kind':'diagnostics','nodes':['node-01'],'template':'shell'},
                     {'kind':'diagnostics','nodes':['node-01'],'template':[]},
                     {'kind':'diagnostics','nodes':['node-01'],'template':'system','command':'id'}):
            with self.assertRaises(ValueError):exp.launch_plan(plan)
        for action in ('terminal_kernel;id','terminal_shell','shell','diag_kernel'):
            with self.assertRaises(ValueError):exp.launch_task('node-01',action)
        exp.launch_plan({'kind':'diagnostics','nodes':['node-02'],'template':'system'});exp.worker.join(3)
        self.assertEqual(exp.state()['current']['state'],'failed')
        self.assertNotIn('runbook',exp.state()['milestones'])
