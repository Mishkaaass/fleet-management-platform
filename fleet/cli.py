"""Local operator tool: no implicit broadcast or privileged action."""
import argparse
import json
import uuid
from pathlib import Path
import grpc
from .rpc import Client
from .store import ACTIONS


def operator(state):
    p=Path(state)
    return Client('localhost:'+ (p/'port').read_text().strip(),p/'ca.crt',p/'fleet-operator.crt',p/'fleet-operator.key')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--state',required=True,help='private lab directory printed by launcher')
    s=p.add_subparsers(dest='cmd',required=True)
    s.add_parser('status')
    details=s.add_parser('node',help='read retained measurements and recent records for one enrolled node')
    details.add_argument('--node',required=True)
    task=s.add_parser('submit')
    task.add_argument('--node',required=True)
    task.add_argument('--action',required=True,choices=sorted(ACTIONS))
    task.add_argument('--request-id',default=None)
    rollout=s.add_parser('rollout',help='start approved local release rollout in explicit node order')
    rollout.add_argument('--nodes',nargs='+',required=True)
    rollout.add_argument('--target',choices=['v1','v2','bad','config_standard','config_responsive','config_conservative'],required=True)
    rollout.add_argument('--request-id',default=None)
    a=p.parse_args()
    c=operator(a.state)
    try:
        if a.cmd=='status':
            result=c.call('Snapshot')
        elif a.cmd=='node':
            result=c.call('NodeDetails',{'node':a.node})
        elif a.cmd=='rollout':
            result=c.call('StartRollout',{'nodes':a.nodes,'target':a.target,'request_id':a.request_id or uuid.uuid4().hex})
        else:
            result=c.call('Submit',{'node':a.node,'action':a.action,'request_id':a.request_id or uuid.uuid4().hex})
        print(json.dumps(result,indent=2,sort_keys=True))
    except grpc.RpcError as e:
        p.exit(1,'RPC '+e.code().name+': '+e.details()+'\n')
    finally:
        c.close()

if __name__=='__main__':
    main()
