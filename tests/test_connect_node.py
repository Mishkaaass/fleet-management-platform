import importlib.util
import tempfile
import unittest
import subprocess
from unittest.mock import patch, Mock
from pathlib import Path
spec=importlib.util.spec_from_file_location('connect_node',Path(__file__).resolve().parents[1]/'scripts/connect-node.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)

class ConnectNodeTests(unittest.TestCase):
    def test_verified_agent_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);project='fleet-cluster-123456abcdef';state=root/'.lab'/project;state.mkdir(parents=True)
            (state/'compose.json').touch()
            mounts=[{'Destination':d,'Type':'bind','RW':False,'Source':str(state/'cert')} for d in ('/tls/ca.crt','/tls/identity.crt','/tls/identity.key')]
            mounts.append({'Destination':'/var/lib/fleet','Type':'volume','Name':project+'_node-02-state'})
            obj={'Id':'a'*64,'Config':{'Hostname':'node-02','Image':project+':candidate','User':'1000:1000','Labels':{'com.docker.compose.project':project,'com.docker.compose.service':'node-02'}},'State':{'Running':True},'HostConfig':{'ReadonlyRootfs':True,'CapDrop':['ALL'],'SecurityOpt':['no-new-privileges:true']},'Mounts':mounts}
            self.assertEqual(module.checked_agent(obj,'node-02',1000,1000,root),('a'*64,project))
            with self.assertRaises(RuntimeError):module.checked_agent(obj,'node-01',1000,1000,root)
            with self.assertRaises(RuntimeError):module.checked_agent(obj,'node-02',0,0,root)
            obj['Mounts'].append({'Destination':'/host','Type':'bind','Source':'/'})
            with self.assertRaises(RuntimeError):module.checked_agent(obj,'node-02',1000,1000,root)
            obj['Mounts'].pop();obj['HostConfig']['Privileged']=True
            with self.assertRaises(RuntimeError):module.checked_agent(obj,'node-02',1000,1000,root)

    def test_fixture_readback_uses_noninteractive_exact_container(self):
        path='/var/lib/fleet/release/security-lab/'+module.NAME
        digest='a'*64
        engine=['sudo','-n','docker','--host','unix:///var/run/docker.sock']
        with patch.object(module.subprocess,'run',side_effect=[Mock(stdout=digest+'  '+path+'\n'),Mock(stdout='644\n')]) as run:
            self.assertEqual(module.read_security_fixture(engine,{},'b'*64,1000,1000),{'sha256':digest,'mode':'0644'})
            base=engine+['exec','--user','1000:1000','b'*64]
            self.assertEqual(run.call_args_list[0].args[0],base+['sha256sum','--',path])
            self.assertEqual(run.call_args_list[1].args[0],base+['stat','-c','%a','--',path])
            for call in run.call_args_list:
                self.assertEqual(call.kwargs['stdin'],subprocess.DEVNULL)
                self.assertEqual(call.kwargs['timeout'],20)
                self.assertTrue(call.kwargs['check'])

    def test_fixture_readback_fails_closed(self):
        with patch.object(module.subprocess,'run') as run:
            with self.assertRaises(ValueError):module.read_security_fixture(['docker'],{},'not-an-id',1000,1000)
            with self.assertRaises(ValueError):module.read_security_fixture(['docker'],{},'b'*64,0,1000)
            run.assert_not_called()
            run.side_effect=subprocess.TimeoutExpired('docker',20)
            with self.assertRaisesRegex(RuntimeError,'read timed out: sha256sum'):
                module.read_security_fixture(['docker'],{},'b'*64,1000,1000)
            run.side_effect=[Mock(stdout='wrong output'),Mock(stdout='644')]
            with self.assertRaisesRegex(RuntimeError,'unexpected independent fixture output'):
                module.read_security_fixture(['docker'],{},'b'*64,1000,1000)
