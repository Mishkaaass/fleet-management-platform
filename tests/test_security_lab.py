import hashlib
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock
from fleet.security_lab import SecurityLab, EXPECTED, NAME, valid_audit
from fleet.store import Store, Conflict
from fleet.experience import Experience


@unittest.skipIf(os.geteuid()==0, 'requires an unprivileged user')
class RealSecurityTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)
        active=self.root/'active';active.write_bytes(b'known executable fixture');active.chmod(0o700)
        self.key=self.root/'identity.key';self.key.write_bytes(b'test metadata only');self.key.chmod(0o600)
        self.release=SimpleNamespace(dir=self.root,version='v1',manifest={'v1':hashlib.sha256(active.read_bytes()).hexdigest()})
        self.s=SecurityLab(self.release,self.key)
        self.fixture=self.s.root/NAME

    def test_real_integrity_and_mode_lifecycle(self):
        initial=self.s.audit();self.assertTrue(valid_audit(initial));self.assertTrue(initial['policy_baseline'])
        self.assertEqual(initial['policy_sha256'],EXPECTED);self.assertEqual(initial['policy_mode'],'0600')
        after=self.s.execute('security_drill');self.assertTrue(valid_audit(after));self.assertFalse(after['policy_baseline'])
        self.assertIn('policy_digest_mismatch',after['findings']);self.assertIn('policy_permissions',after['findings'])
        self.assertEqual(self.fixture.stat().st_mode&0o777,0o644)
        self.assertEqual(SecurityLab(self.release,self.key).audit(),after)
        self.assertEqual(self.s.execute('security_repair'),initial)
        self.assertEqual(self.fixture.stat().st_mode&0o777,0o600)

    def test_external_drift_detected_and_other_findings_not_hidden(self):
        self.fixture.write_bytes(b'independent local fixture edit')
        self.key.chmod(0o644)
        (self.root/'active').write_bytes(b'changed executable fixture')
        found=self.s.audit();self.assertIn('policy_digest_mismatch',found['findings']);self.assertIn('key_permissions',found['findings']);self.assertIn('release_integrity',found['findings'])
        fixed=self.s.execute('security_repair');self.assertTrue(fixed['policy_baseline']);self.assertEqual(set(fixed['findings']),set(found['findings'])-{'policy_digest_mismatch'})
        self.assertEqual(self.key.stat().st_mode&0o777,0o644)
        self.assertEqual((self.root/'active').read_bytes(),b'changed executable fixture')

    def test_links_and_unexpected_files_refused(self):
        target=self.root/'external';target.write_bytes(b'do not change')
        for link in (lambda: self.fixture.symlink_to(target),lambda: os.link(target,self.fixture)):
            self.fixture.unlink();link()
            self.assertIn('policy_unreadable_or_unsafe',self.s.audit()['findings'])
            with self.assertRaises((OSError,ValueError)):self.s.execute('security_repair')
            self.assertEqual(target.read_bytes(),b'do not change')
        with self.assertRaises(ValueError):self.s.execute('security_shell')

    def test_deleted_fixture_not_silently_reset_on_restart(self):
        self.fixture.unlink();s=SecurityLab(self.release,self.key)
        self.assertIn('policy_unreadable_or_unsafe',s.audit()['findings'])
        self.assertTrue(s.execute('security_repair')['policy_baseline'])


class SecurityPolicyTests(unittest.TestCase):
    def test_store_opt_in_and_query_portability(self):
        with tempfile.TemporaryDirectory() as t:
            s=Store(Path(t)/'db')
            s.heartbeat('node-01',True,True,True,security=True)
            s.heartbeat('node-02',True,True,True)
            self.assertEqual([n['security'] for n in s.snapshot()['nodes']],[1,0])
            for action in ('security_audit','security_drill','security_repair'):
                with self.assertRaises(Conflict):s.submit('node-02',action,'denied-'+action)
            with self.assertRaises(ValueError):s.heartbeat('node-02',False,False,security=True)
            with self.assertRaises(Conflict):s.submit('node-01','security_arbitrary','invalid')
            result={'policy_baseline':True,'policy_sha256':EXPECTED,'expected_policy_sha256':EXPECTED,'policy_mode':'0600','release_sha256':'a'*64,'expected_release_sha256':'a'*64,'release_mode':'0700','release_version':'v1','key_mode':'0600','uid':1000,'effective_caps':'0000000000000000','no_new_privs':'1','seccomp':'2','findings':[],'status':'checks_passed','scope':'local lab controls only'}
            jid=s.submit('node-01','security_audit','first');lease=s.claim('node-01')
            with self.assertRaises(ValueError):s.complete('node-01',jid,lease['token'],True,{**result,'key_mode':'0644'})
            s.complete('node-01',jid,lease['token'],True,result)
            self.assertEqual(s.snapshot()['nodes'][0]['security_observation']['id'],jid)
            self.assertEqual(s.node_details('node-01')['latest']['security']['id'],jid)
            self.assertTrue(any(a['event']=='security_checks_passed' for a in s.snapshot()['audit']))
            s.heartbeat('node-01',True,True,True,security=False)
            self.assertIsNone(s.snapshot()['nodes'][0]['security_observation'])
        pg=Store.__new__(Store);pg.dsn='test';c=Mock();c.execute.return_value.fetchone.return_value=None
        self.assertIsNone(pg._latest_security(c,'node-01'))
        sql,args=c.execute.call_args.args
        self.assertEqual(args,('node-01',));self.assertEqual(sql.count('%s'),1);self.assertNotIn('%',sql.replace('%s',''))

    def test_browser_scope_and_gate_catalog(self):
        x=Experience(None,2);self.addCleanup(x.close)
        for plan in ({'kind':'security','nodes':['node-01','node-02'],'operation':'drill'},
                     {'kind':'security','nodes':['node-03'],'operation':'audit'},
                     {'kind':'security','nodes':['node-01','node-01'],'operation':'audit'},
                     {'kind':'security','nodes':['node-01'],'operation':'repair','path':'/etc/passwd'},
                     {'kind':'security','nodes':['node-01'],'operation':'shell'}):
            with self.assertRaises(ValueError):x.launch_plan(plan)
        for action in ('security_drill','security_repair'):
            with self.assertRaises(ValueError):x.launch_task('node-01',action)
