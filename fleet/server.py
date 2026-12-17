import argparse
import os
from pathlib import Path
import signal
from .rpc import server
from .store import Store


def main():
    p=argparse.ArgumentParser()
    for arg in ('ca','cert','key','port-file'):
        p.add_argument('--'+arg,required=True)
    p.add_argument('--sqlite')
    p.add_argument('--port',type=int,default=0)
    p.add_argument('--container-lab', action='store_true', help='only for the isolated Compose lab')
    a=p.parse_args()
    dsn=os.environ.get('FLEET_DATABASE_URL')
    if bool(dsn)==bool(a.sqlite):
        p.error('choose exactly one database: --sqlite or FLEET_DATABASE_URL')
    if os.geteuid()==0:
        p.error('do not run as root')
    if a.container_lab and (not dsn or a.port != 50051):
        p.error('container lab requires dedicated PostgreSQL and port 50051')
    store=Store(a.sqlite,dsn,container_lab=a.container_lab)
    srv,port=server(store,a.ca,a.cert,a.key,a.port,container_lab=a.container_lab)
    Path(a.port_file).write_text(str(port),encoding='ascii')
    def stop(*_):
        srv.stop(2)
    signal.signal(signal.SIGTERM,stop)
    signal.signal(signal.SIGINT,stop)
    srv.wait_for_termination()

if __name__=='__main__':
    main()
