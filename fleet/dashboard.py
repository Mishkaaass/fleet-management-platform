"""Read-only by default; explicit experience mode has a bounded local POST route."""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from .metrics import exposition
from .experience import ScenarioRejected

HTML=Path(__file__).with_name('dashboard.html')

def start_dashboard(client,port=18787,experience=None):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.headers.get('Host') not in (f'localhost:{self.server.server_port}',f'127.0.0.1:{self.server.server_port}'):
                self.send_error(403);return
            if self.path=='/':
                self.reply(200,'text/html; charset=utf-8',(HTML.with_name('experience.html') if experience else HTML).read_bytes())
            elif self.path=='/snapshot':
                try:
                    self.reply(200,'application/json',json.dumps(client.call('Snapshot',timeout=3)).encode())
                except Exception:
                    self.reply(503,'application/json',b'{"error":"controller unavailable"}')
            elif self.path=='/metrics':
                try:
                    self.reply(200,'text/plain; version=0.0.4; charset=utf-8',exposition(client.call('Snapshot',timeout=3)))
                except Exception:
                    self.reply(503,'text/plain; charset=utf-8',b'controller unavailable\n')
            elif experience and self.path.startswith('/experience/node/'):
                if not experience.authorized(self.headers.get('X-Fleet-Session')):
                    self.send_error(403);return
                node=self.path.removeprefix('/experience/node/')
                if node not in experience.nodes:
                    self.send_error(404);return
                try:
                    self.reply(200,'application/json',json.dumps(client.call('NodeDetails',{'node':node},timeout=3)).encode())
                except Exception:
                    self.reply(503,'application/json',b'{"error":"node records unavailable"}')
            elif experience and self.path=='/experience/state':
                if not experience.authorized(self.headers.get('X-Fleet-Session')):
                    self.send_error(403);return
                self.reply(200,'application/json',json.dumps(experience.state()).encode())
            elif experience and self.path in ('/experience.js','/experience.css','/trace.js'):
                self.reply(200, 'application/javascript; charset=utf-8' if self.path.endswith('.js') else 'text/css; charset=utf-8', HTML.with_name(self.path[1:]).read_bytes())
            elif self.path=='/dashboard.js':
                self.reply(200,'application/javascript; charset=utf-8',HTML.with_name('dashboard.js').read_bytes())
            elif self.path=='/dashboard.css':
                self.reply(200,'text/css; charset=utf-8',HTML.with_name('dashboard.css').read_bytes())
            else:
                self.send_error(404)
        def do_POST(self):
            if not experience:
                self.send_error(501);return
            host=self.headers.get('Host')
            if host not in (f'localhost:{self.server.server_port}',f'127.0.0.1:{self.server.server_port}') or self.headers.get('Origin')!='http://'+host or not experience.authorized(self.headers.get('X-Fleet-Session')):
                self.send_error(403);return
            if self.path not in ('/experience/run','/experience/continue','/experience/task','/experience/plan','/experience/reject'):
                self.send_error(404);return
            if self.headers.get('Content-Type')!='application/json' or self.headers.get('Transfer-Encoding') or len(self.headers.get_all('Content-Length',[]))!=1:
                self.send_error(400);return
            try:
                size=int(self.headers['Content-Length'])
                if not 1<=size<=512:raise ValueError()
                data=json.loads(self.rfile.read(size))
                if not isinstance(data,dict):raise ValueError()
                if self.path=='/experience/continue':
                    if set(data)!={'run_id'} or type(data['run_id']) is not str:raise ValueError()
                    experience.continue_run(data['run_id'])
                    rid=data['run_id']
                elif self.path=='/experience/reject':
                    if set(data)!={'run_id'} or type(data['run_id']) is not str:raise ValueError()
                    experience.reject_plan(data['run_id']);rid=data['run_id']
                elif self.path=='/experience/plan':
                    rid=experience.launch_plan(data)
                elif self.path=='/experience/task':
                    if set(data)!={'node','action'}:raise ValueError()
                    rid=experience.launch_task(data['node'],data['action'])
                else:
                    if set(data) not in ({'scenario'},{'scenario','guided'}):raise ValueError()
                    rid=experience.launch(data['scenario'],data.get('guided',False))
            except (ValueError, UnicodeError):
                self.reply(400,'application/json',b'{"error":"invalid scenario request"}');return
            except ScenarioRejected as exc:
                self.reply(409,'application/json',json.dumps({'error':str(exc)}).encode());return
            self.reply(202,'application/json',json.dumps({'run_id':rid}).encode())
        def setup(self):
            self.request.settimeout(5)
            super().setup()
        def reply(self,code,ctype,body):
            self.send_response(code);self.send_header('Content-Type',ctype);self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
            self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer')
            self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
            self.end_headers();self.wfile.write(body)
        def log_message(self,*_):pass
    return ThreadingHTTPServer(('127.0.0.1',port),Handler)
