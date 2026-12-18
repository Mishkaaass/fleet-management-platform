import json
import grpc
import subprocess
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch, Mock
from scripts.cluster import config, Cluster, select_postgres_digest, active_fleet_projects, require_resources, verify_database_runtime
from scripts.scan import scan_images
from fleet.releases import ReleaseWorker, digest

class ClusterTests(unittest.TestCase):
    def test_active_fleet_detection_ignores_unrelated_projects(self):
        with patch("scripts.cluster.subprocess.check_output",return_value="autogo\nfleet-cluster-123456abcdef\nfleet-cluster-123456abcdef\nfleet-cluster-evil\n") as query:
            self.assertEqual(active_fleet_projects(["docker"],{}),["fleet-cluster-123456abcdef"])
            self.assertEqual(query.call_args.args[0][1],"ps")

    def test_shared_resource_guard(self):
        with patch('scripts.cluster.shutil.disk_usage', return_value=Mock(free=9*1024**3)):
            with patch('scripts.cluster.available_memory_mib', return_value=2000):
                require_resources(2)
                with self.assertRaisesRegex(RuntimeError, 'available memory'):
                    require_resources(4)
            with self.assertRaises(ValueError):
                require_resources(1)
        with patch('scripts.cluster.shutil.disk_usage', return_value=Mock(free=1)):
            with self.assertRaisesRegex(RuntimeError, 'free disk'):
                require_resources(2)

    def test_compose_isolation(self):
        state=Path('/tmp/fleet-test')
        cfg=config(state,'fleet-cluster-123456abcdef',8,1000,1000,'a'*48,'b'*48)
        services=cfg['services']; self.assertEqual(len(services),10)
        self.assertTrue(cfg['networks']['agents']['internal'])
        self.assertTrue(cfg['networks']['database']['internal'])
        self.assertEqual(services['database']['networks'],['database'])
        self.assertEqual(services['database']['image'],'fleet-cluster-123456abcdef:postgres-candidate')
        self.assertEqual(services['database']['build']['args']['POSTGRES_BASE'],'postgres:16-alpine3.24')
        self.assertEqual(services['database']['build']['target'],'database-runtime')
        self.assertEqual(services['controller']['build']['target'],'fleet-runtime')
        self.assertNotIn('ports',services['database'])
        self.assertEqual(services['controller']['ports'],[{'target':50051,'host_ip':'127.0.0.1','protocol':'tcp'}])
        for i in range(1,9):
            n=f'node-{i:02}'; agent=services[n]
            self.assertEqual(agent['networks'],['agents'])
            self.assertEqual(agent['user'],'1000:1000');self.assertTrue(agent['init']);self.assertTrue(agent['read_only'])
            self.assertEqual(agent['cap_drop'],['ALL']);self.assertIn('no-new-privileges:true',agent['security_opt'])
            self.assertNotIn('ports',agent);self.assertNotIn('environment',agent)
            self.assertIn(n+'-state:/var/lib/fleet',agent['volumes'])
            self.assertIn(str(state/f'node-{n}.key')+':/tls/identity.key:ro',agent['volumes'])
            self.assertNotIn('fleet-operator',json.dumps(agent));self.assertNotIn('docker.sock',json.dumps(agent))
        self.assertEqual(len(cfg['volumes']),9)
    def test_database_runtime_preserves_privilege_drop(self):
        dockerfile=(Path(__file__).resolve().parents[1]/'deploy/cluster/Dockerfile').read_text()
        stage=dockerfile.split(' AS database-patched\n',1)[1].split('\nFROM ',1)[0]
        self.assertIn('apk upgrade --no-cache',stage)
        self.assertIn('apk add --no-cache su-exec',stage)
        self.assertIn('rm -f /usr/local/bin/gosu /usr/local/bin/su-exec',stage)
        self.assertIn('cp "$(command -v su-exec)" /usr/local/bin/gosu',stage)
        self.assertIn('cmp -s /usr/local/bin/gosu "$(command -v su-exec)"',stage)
        self.assertIn('test "$(gosu postgres id -u)" != 0',stage)
        runtime=dockerfile.split('FROM scratch AS database-runtime\n',1)[1].split('\nFROM ',1)[0]
        for setting in ('COPY --from=database-patched / /','PGDATA=/var/lib/postgresql/data',
                        'VOLUME /var/lib/postgresql/data','ENTRYPOINT ["docker-entrypoint.sh"]',
                        'STOPSIGNAL SIGINT','CMD ["postgres"]'):
            self.assertIn(setting,runtime)
        self.assertNotIn('RUN ',runtime)

    @staticmethod
    def database_image_metadata():
        return {'Id':'sha256:'+'a'*64,'RootFS':{'Layers':['sha256:'+'b'*64]},
                'Config':{'Entrypoint':['docker-entrypoint.sh'],'Cmd':['postgres'],
                          'StopSignal':'SIGINT','Env':['PGDATA=/var/lib/postgresql/data'],
                          'Volumes':{'/var/lib/postgresql/data':{}}}}

    def test_database_readback_checks_exact_image_and_no_network(self):
        info=self.database_image_metadata()
        with patch('scripts.cluster.subprocess.check_output',return_value=json.dumps(info)), patch('scripts.cluster.subprocess.run',return_value=Mock(stdout='postgres (PostgreSQL) 16.16')) as run:
            self.assertEqual(verify_database_runtime(['docker'],{},'database'),info['Id'])
        args=run.call_args.args[0]
        self.assertIn(info['Id'],args)
        self.assertEqual(args[args.index('--network')+1],'none')
        self.assertEqual(args[args.index('--user')+1],'postgres')
        self.assertIn('--read-only',args)
        self.assertIn('--pull=never',args)
        self.assertEqual(run.call_args.kwargs['stdin'],subprocess.DEVNULL)
        self.assertIn('cmp -s /usr/local/bin/gosu',args[-1])
        self.assertIn('test ! -L /usr/local/bin/gosu',args[-1])

    def test_database_readback_rejects_inherited_layers_or_bad_metadata(self):
        for key,value in [('Layers',['sha256:'+'b'*64,'sha256:'+'c'*64]),('StopSignal','SIGTERM')]:
            info=self.database_image_metadata()
            info['RootFS' if key=='Layers' else 'Config'][key]=value
            with patch('scripts.cluster.subprocess.check_output',return_value=json.dumps(info)), patch('scripts.cluster.subprocess.run') as run:
                with self.assertRaises(RuntimeError):verify_database_runtime(['docker'],{},'database')
                run.assert_not_called()

    def test_monitor_is_explicit_and_demo_only(self):
        cfg=config(Path('/tmp/fleet-test'),'fleet-cluster-123456abcdef',4,1000,1000,'a'*48,'b'*48,monitor=True)
        self.assertIn('--monitor-demo',cfg['services']['node-01']['command'])
        for n in ('node-02','node-03','node-04'):
            self.assertNotIn('--monitor-demo',cfg['services'][n]['command'])

    def test_fleet_monitor_explicitly_enables_every_demo_worker(self):
        args=(Path('/tmp/fleet-test'),'fleet-cluster-123456abcdef',4,1000,1000,'a'*48,'b'*48)
        cfg=config(*args,monitor=True,fleet_monitor=True)
        for i in range(1,5):
            cmd=cfg['services'][f'node-{i:02}']['command']
            self.assertTrue({'--demo-service','--auto-recover-demo','--monitor-demo'}<=set(cmd))
        with self.assertRaisesRegex(ValueError,'explicit monitoring'):
            config(*args,fleet_monitor=True)

    def test_config_rejects_unsafe_scope(self):
        for project,n,uid,gid in [('existing',4,1000,1000),('fleet-cluster-123456abcdef',1,1000,1000),('fleet-cluster-123456abcdef',4,0,1000)]:
            with self.assertRaises(ValueError):config(Path('/tmp/fleet-test'),project,n,uid,gid,'a'*48,'b'*48)
        with self.assertRaises(ValueError):config(Path('/tmp/fleet-test'),'fleet-cluster-123456abcdef',4,1000,1000,'a'*48,'a'*48)

    def test_container_diagnostics_capture_stderr(self):
        cluster=Cluster.__new__(Cluster);cluster.command=['docker','compose'];cluster.env={}
        with patch('scripts.cluster.subprocess.run',return_value=Mock(stdout='agent traceback')) as run:
            self.assertEqual(cluster.compose('logs',capture=True,merge_stderr=True),'agent traceback')
            self.assertEqual(run.call_args.kwargs['stderr'],subprocess.STDOUT)
            self.assertEqual(run.call_args.kwargs['stdout'],subprocess.PIPE)

    def test_compose_commands_have_bounded_waits(self):
        cluster=Cluster.__new__(Cluster);cluster.command=['docker','compose'];cluster.env={}
        with patch('scripts.cluster.subprocess.run',return_value=Mock(stdout='')) as run:
            for command,limit in [('exec',60),('logs',60),('build',600),('up',240),('down',90),('stop',60)]:
                cluster.compose(command)
                self.assertEqual(run.call_args.kwargs['timeout'],limit)

    def test_build_scans_both_patched_runtime_images_before_start(self):
        with tempfile.TemporaryDirectory() as tmp:
            cluster=Cluster.__new__(Cluster)
            cluster.state=Path(tmp);cluster.project='fleet-cluster-123456abcdef'
            cluster.file=cluster.state/'compose.json';cluster.nodes=2
            cluster.file.write_text(json.dumps(config(cluster.state,cluster.project,2,1000,1000,'a'*48,'b'*48)))
            cluster.engine=['docker'];cluster.env={};cluster.scan=True;cluster.started=False
            cluster.compose=Mock()
            base='postgres@sha256:'+'a'*64
            with patch('scripts.cluster.resolve_postgres',return_value=base), patch('scripts.cluster.subprocess.check_output',return_value='[]'), patch('scripts.cluster.verify_database_runtime',return_value='sha256:'+'b'*64) as readback, patch('scripts.scan.scan_images',side_effect=RuntimeError('blocked')) as scan:
                with self.assertRaisesRegex(RuntimeError,'blocked'):
                    cluster.start()
            cfg=json.loads(cluster.file.read_text())
            self.assertEqual(cfg['services']['database']['build']['args']['POSTGRES_BASE'],base)
            self.assertEqual(cfg['services']['database']['image'],cluster.project+':postgres-candidate')
            cluster.compose.assert_any_call('build','--no-cache','controller','database')
            readback.assert_called_once_with(cluster.engine,cluster.env,cluster.project+':postgres-candidate')
            scan.assert_called_once_with(cluster.engine,cluster.env,cluster.state,cluster.project+':candidate',cluster.project+':postgres-candidate')
            self.assertFalse(cluster.started)
            self.assertFalse(any(c.args[0]=='up' for c in cluster.compose.call_args_list))

    def test_both_images_report_even_when_first_gate_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            state=Path(tmp);manifest=state/'scanned-images.json'
            manifest.write_text('stale')
            def scan_command(args,**kwargs):
                failed=args[-1]=='sha256:'+'a'*64 and 'CRITICAL' in args
                return Mock(returncode=1 if failed else 0)
            with patch('scripts.scan.subprocess.check_output',side_effect=['sha256:'+'a'*64,'sha256:'+'b'*64]) as inspect, patch('scripts.scan.subprocess.run',side_effect=scan_command) as run:
                with self.assertRaisesRegex(RuntimeError,'fleet: CRITICAL'):
                    scan_images(['docker'],{},state,'fleet-image','db-image')
            self.assertEqual(inspect.call_count,2)
            self.assertEqual(run.call_count,8)
            self.assertFalse(manifest.exists())
            for role,image in [('fleet','a'),('postgres','b')]:
                commands=[c.args[0] for c in run.call_args_list if c.args[0][-1]=='sha256:'+image*64]
                self.assertTrue(any(str(state/f'{role}-sbom.json') in c for c in commands))
                self.assertTrue(any('CRITICAL' in c and '--ignore-unfixed' not in c and '--exit-code' in c for c in commands))
                self.assertTrue(any('HIGH' in c and '--ignore-unfixed' in c and '--exit-code' in c for c in commands))

    def test_startup_does_not_hide_deterministic_rpc_failure(self):
        class Failure(grpc.RpcError):
            def code(self):return grpc.StatusCode.UNKNOWN
        cluster=Cluster.__new__(Cluster);cluster.client=Mock()
        cluster.client.call.side_effect=Failure()
        with self.assertRaisesRegex(RuntimeError,'Snapshot failed: UNKNOWN'):
            cluster.startup_snapshot()

    def test_cleanup_releases_networks_without_removing_volumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            cluster=Cluster.__new__(Cluster)
            cluster.state=Path(tmp);cluster.project='fleet-cluster-123456abcdef'
            cluster.client=Mock();cluster.started=True;cluster.engine=['docker'];cluster.env={}
            cluster.compose=Mock(return_value='private log')
            with patch('scripts.cluster.subprocess.check_output',return_value='') as inspect:
                cluster.close()
            cluster.compose.assert_any_call('down','--timeout','10')
            self.assertFalse(cluster.started)
            self.assertEqual(inspect.call_count,2)
            self.assertEqual((cluster.state/'container-tail.log').stat().st_mode & 0o777,0o600)
            self.assertEqual((cluster.state/'container-status.log').stat().st_mode & 0o777,0o600)
            cluster.compose.assert_any_call('logs','--no-color','--tail','100',capture=True,merge_stderr=True)
            cluster.client.close.assert_called_once()
            self.assertTrue(all('-v' not in c.args and '--rmi' not in c.args for c in cluster.compose.call_args_list))

    def test_cleanup_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as tmp:
            cluster=Cluster.__new__(Cluster)
            cluster.state=Path(tmp);cluster.project='fleet-cluster-123456abcdef'
            cluster.client=None;cluster.started=True;cluster.engine=['docker'];cluster.env={}
            cluster.compose=Mock(return_value='')
            with patch('scripts.cluster.subprocess.check_output',return_value='remaining-network'):
                with self.assertRaisesRegex(RuntimeError,'cleanup incomplete'):
                    cluster.close()
            self.assertTrue(cluster.started)

    def test_postgres_requires_single_official_digest(self):
        expected='postgres@sha256:'+'a'*64
        self.assertEqual(select_postgres_digest(['docker.io/library/'+expected,expected]),expected)
        for bad in ([],['other/'+expected], [expected,'postgres@sha256:'+'b'*64]):
            with self.assertRaises(RuntimeError): select_postgres_digest(bad)

class PersistentReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.catalog=self.root/'catalog';self.catalog.mkdir();self.state=self.root/'state'
        for v in ('v1','v2','bad'):(self.catalog/v).write_text(v)
        (self.catalog/'manifest.json').write_text(json.dumps({v:digest(self.catalog/v) for v in ('v1','v2','bad')}))
    def existing(self,version):
        self.state.mkdir(mode=0o700);active=self.state/'active';active.write_text(version);active.chmod(0o700)
    def test_restart_infers_exact_version_and_locks_state(self):
        self.existing('v2')
        with patch.object(ReleaseWorker,'_start',return_value={'healthy':True}) as start:
            worker=ReleaseWorker(self.catalog,self.state)
            try:
                self.assertEqual(worker.version,'v2');start.assert_called_once()
                with self.assertRaises(BlockingIOError):ReleaseWorker(self.catalog,self.state)
            finally:worker.close()
            again=ReleaseWorker(self.catalog,self.state)
            try:self.assertEqual(again.version,'v2')
            finally:again.close()
    def test_unknown_or_symlink_active_refused(self):
        self.existing('unknown')
        with self.assertRaises(ValueError):ReleaseWorker(self.catalog,self.state)
        (self.state/'active').unlink();(self.state/'active').symlink_to(self.catalog/'v2')
        with self.assertRaises(ValueError):ReleaseWorker(self.catalog,self.state)
    def test_unhealthy_known_version_is_not_silently_reset(self):
        self.existing('bad')
        with patch.object(ReleaseWorker,'_start',return_value={'healthy':False}):
            worker=ReleaseWorker(self.catalog,self.state)
            try:self.assertEqual(worker.version,'bad');self.assertEqual((self.state/'active').read_text(),'bad')
            finally:worker.close()
