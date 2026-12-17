import http.client
import threading
import unittest
from fleet.dashboard import start_dashboard


class FakeClient:
    def call(self, method, timeout):
        assert method=='Snapshot'
        return {'nodes': [], 'jobs': [], 'audit': [], 'counts': {}, 'database':'sqlite'}


class DashboardTests(unittest.TestCase):
    def test_local_read_only_http_boundary(self):
        server=start_dashboard(FakeClient(),0)
        t=threading.Thread(target=server.serve_forever,daemon=True)
        t.start()
        self.addCleanup(t.join,2)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        c=http.client.HTTPConnection('127.0.0.1',server.server_port,timeout=2)
        self.addCleanup(c.close)
        c.request('GET','/snapshot')
        r=c.getresponse()
        self.assertEqual(r.status,200)
        self.assertEqual(r.getheader('Cache-Control'),'no-store')
        self.assertIn(b'"database": "sqlite"',r.read())
        c.request('GET','/metrics')
        r=c.getresponse();self.assertEqual(r.status,200);self.assertIn(b'fleet_nodes_online 0',r.read())
        c.request('GET','/metrics',headers={'Host':'untrusted.example'})
        r=c.getresponse();self.assertEqual(r.status,403);r.read()
        c.request('GET','/',headers={'Host':'untrusted.example'})
        r=c.getresponse();self.assertEqual(r.status,403);r.read()
        c.request('POST','/snapshot',body=b'{}')
        r=c.getresponse();self.assertEqual(r.status,501);r.read()
        c.request('GET','/dashboard.js')
        r=c.getresponse();self.assertEqual(r.status,200);self.assertIn(b'textContent',r.read())


if __name__=='__main__':
    unittest.main()
