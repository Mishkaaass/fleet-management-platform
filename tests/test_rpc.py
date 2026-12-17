import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import grpc
from fleet.rpc import Client, SERVICE, encode, decode, server
from fleet.store import Store
from scripts.pki import generate


class RPCTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = TemporaryDirectory()
        cls.path = Path(cls.temp.name)
        generate(cls.path, ['fleet-controller', 'fleet-operator', 'node-alpha', 'node-beta'])
        cls.store = Store(cls.path/'db.sqlite')
        cls.server, port = server(cls.store, cls.path/'ca.crt', cls.path/'fleet-controller.crt', cls.path/'fleet-controller.key', 0)
        cls.target = f'localhost:{port}'
        cls.operator = cls.client('fleet-operator')
        cls.alpha = cls.client('node-alpha')
        cls.beta = cls.client('node-beta')
        cls.alpha.call('Heartbeat', {'demo': False, 'auto_recover': False})
        cls.beta.call('Heartbeat', {'demo': False, 'auto_recover': False})

    @classmethod
    def client(cls, name):
        return Client(cls.target, cls.path/'ca.crt', cls.path/(name+'.crt'), cls.path/(name+'.key'))

    @classmethod
    def tearDownClass(cls):
        for c in (cls.operator, cls.alpha, cls.beta):
            c.close()
        cls.server.stop(0).wait()
        cls.temp.cleanup()

    def test_no_client_certificate(self):
        creds = grpc.ssl_channel_credentials(root_certificates=(self.path/'ca.crt').read_bytes())
        with grpc.secure_channel(self.target, creds) as ch:
            with self.assertRaises(grpc.RpcError) as cm:
                ch.unary_unary('/'+SERVICE+'/Snapshot', request_serializer=encode, response_deserializer=decode)({}, timeout=2)
            self.assertEqual(cm.exception.code(), grpc.StatusCode.UNAVAILABLE)

    def test_node_cannot_read_fleet_or_submit(self):
        for method, data in [('Snapshot', {}), ('Submit', {}), ('StartRollout', {}), ('NodeDetails', {'node':'beta'})]:
            with self.assertRaises(grpc.RpcError) as cm:
                self.alpha.call(method, data)
            self.assertEqual(cm.exception.code(), grpc.StatusCode.PERMISSION_DENIED)

    def test_node_details_operator_scope_and_validation(self):
        r=self.operator.call('NodeDetails',{'node':'beta'})
        self.assertEqual(r['node'],'beta')
        self.assertTrue(all(j['node']=='beta' for j in r['jobs']))
        for data,code in [({'node':'missing'},grpc.StatusCode.NOT_FOUND),({'node':'../beta'},grpc.StatusCode.INVALID_ARGUMENT),({'node':'beta','path':'/'},grpc.StatusCode.INVALID_ARGUMENT)]:
            with self.assertRaises(grpc.RpcError) as cm:self.operator.call('NodeDetails',data)
            self.assertEqual(cm.exception.code(),code)

    def test_operator_cannot_claim_as_node(self):
        with self.assertRaises(grpc.RpcError) as cm:
            self.operator.call('Claim')
        self.assertEqual(cm.exception.code(), grpc.StatusCode.PERMISSION_DENIED)

    def test_invalid_parameters(self):
        for data in [dict(node='alpha', action='inventory;id',request_id='x'), dict(node='alpha', action='disk', request_id='x',command='id')]:
            with self.assertRaises(grpc.RpcError) as cm:
                self.operator.call('Submit', data)
            self.assertEqual(cm.exception.code(), grpc.StatusCode.INVALID_ARGUMENT)

    def test_monitor_heartbeat_contract(self):
        for data in [dict(demo=False,auto_recover=False,demo_health=False), dict(demo=True,auto_recover=True,demo_health='bad'), dict(demo=True,auto_recover=True,demo_health=False,node='beta')]:
            with self.assertRaises(grpc.RpcError) as cm:
                self.alpha.call('Heartbeat',data)
            self.assertEqual(cm.exception.code(),grpc.StatusCode.INVALID_ARGUMENT)
        self.alpha.call('Heartbeat',dict(demo=True,auto_recover=True,demo_health=True))
        self.assertEqual(self.operator.call('Snapshot')['monitor'][0]['node'],'alpha')
        self.alpha.call('Heartbeat',dict(demo=False,auto_recover=False))

    def test_concurrent_identical_submission(self):
        request = {'node':'alpha','action':'disk','request_id':'concurrent'}
        with ThreadPoolExecutor(4) as pool:
            ids = list(pool.map(lambda _:self.operator.call('Submit',request)['job_id'],range(8)))
        self.assertEqual(len(set(ids)),1)
        job = self.alpha.call('Claim')
        self.assertEqual(job['job_id'],ids[0])
        result={'job_id':job['job_id'],'token':job['token'],'ok':True,'result':{'available_bytes':123}}
        with self.assertRaises(grpc.RpcError) as cm:
            self.beta.call('Complete',result)
        self.assertEqual(cm.exception.code(), grpc.StatusCode.FAILED_PRECONDITION)
        self.alpha.call('Complete',result)


if __name__=='__main__':
    unittest.main()
