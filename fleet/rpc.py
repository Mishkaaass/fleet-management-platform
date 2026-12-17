"""Actual gRPC transport with mutual TLS and certificate-bound identities."""
import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import grpc
from google.protobuf.struct_pb2 import Struct
from google.protobuf.json_format import MessageToDict
from .store import ACTIONS, Conflict, Missing

SERVICE = 'fleet.v1.ControlPlane'
OPTIONS = (('grpc.max_receive_message_length', 512 * 1024), ('grpc.max_send_message_length', 512 * 1024))
NODE = re.compile(r'[a-z0-9][a-z0-9-]{0,31}\Z')
RID = re.compile(r'[a-zA-Z0-9_-]{1,80}\Z')
HEX32 = re.compile(r'[a-f0-9]{32}\Z')
HEX48 = re.compile(r'[a-f0-9]{48}\Z')


def encode(data):
    obj = Struct()
    obj.update(data)
    return obj.SerializeToString()


def decode(blob):
    obj = Struct.FromString(blob)
    return MessageToDict(obj)


def identity(ctx):
    names = ctx.auth_context().get('x509_common_name', [])
    if len(names) != 1:
        ctx.abort(grpc.StatusCode.UNAUTHENTICATED, 'one client certificate identity required')
    return names[0].decode('ascii', errors='replace')


def keys(data, expected):
    if not isinstance(data, dict) or set(data) != set(expected):
        raise ValueError('invalid request fields')


def match(value, pattern):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError('invalid identifier')
    return value


def checked_bool(v):
    if type(v) is not bool:
        raise ValueError('boolean required')
    return v


class Handler:
    def __init__(self, store):
        self.store = store

    def call(self, method, data, ctx):
        who = identity(ctx)
        if method in ('Submit', 'Snapshot', 'StartRollout', 'NodeDetails'):
            if who != 'fleet-operator':
                ctx.abort(grpc.StatusCode.PERMISSION_DENIED, 'operator certificate required')
        else:
            if not who.startswith('node-') or not NODE.fullmatch(who[5:]):
                ctx.abort(grpc.StatusCode.PERMISSION_DENIED, 'node certificate required')
        node = who[5:]
        try:
            if method == 'Heartbeat':
                required = {'demo', 'auto_recover'}
                if not required <= set(data) or set(data)-required-{'deployment', 'demo_health', 'packages', 'security'}:
                    raise ValueError('invalid request fields')
                deployment = checked_bool(data.get('deployment', False))
                demo, auto = checked_bool(data['demo']), checked_bool(data['auto_recover'])
                health = checked_bool(data['demo_health']) if 'demo_health' in data else None
                if auto and not demo or health is not None and not (demo and auto):
                    raise ValueError('demo recovery requires demo worker')
                self.store.heartbeat(node, demo, auto, deployment, health, packages=checked_bool(data.get('packages', False)), security=checked_bool(data.get('security', False)))
                return {'ok': True}
            if method == 'Claim':
                keys(data, ())
                return self.store.claim(node)
            if method == 'Complete':
                keys(data, ('job_id', 'token', 'ok', 'result'))
                job = match(data['job_id'], HEX32)
                token = match(data['token'], HEX48)
                ok = checked_bool(data['ok'])
                result = data['result']
                if not isinstance(result, dict) or len(json.dumps(result, allow_nan=False)) > 2048:
                    raise ValueError('invalid result size/type')
                self.store.complete(node, job, token, ok, result)
                return {'ok': True}
            if method == 'Submit':
                keys(data, ('node', 'action', 'request_id'))
                node = match(data['node'], NODE)
                rid = match(data['request_id'], RID)
                action = data['action']
                if not isinstance(action, str) or action not in ACTIONS:
                    raise ValueError('unknown action')
                return {'job_id': self.store.submit(node, action, rid)}
            if method == 'StartRollout':
                keys(data, ('nodes', 'target', 'request_id'))
                nodes = data['nodes']
                if not isinstance(nodes, list) or not 1 <= len(nodes) <= 8:
                    raise ValueError('choose 1–8 nodes')
                nodes = [match(n, NODE) for n in nodes]
                target = data['target']
                if not isinstance(target, str):
                    raise ValueError('invalid target')
                return {'rollout_id': self.store.start_rollout(nodes, target, match(data['request_id'], RID))}
            if method == 'NodeDetails':
                keys(data, ('node',))
                return self.store.node_details(match(data['node'], NODE))
            if method == 'Snapshot':
                keys(data, ())
                return self.store.snapshot()
            raise ValueError('unknown method')
        except ValueError as e:
            ctx.abort(grpc.StatusCode.INVALID_ARGUMENT, str(e))
        except Conflict as e:
            ctx.abort(grpc.StatusCode.FAILED_PRECONDITION, str(e))
        except Missing as e:
            ctx.abort(grpc.StatusCode.NOT_FOUND, str(e))


def read(p):
    return Path(p).read_bytes()


def server(store, ca, cert, key, port, *, container_lab=False):
    handler = Handler(store)
    srv = grpc.server(ThreadPoolExecutor(max_workers=12), options=OPTIONS, maximum_concurrent_rpcs=24)
    methods = {}
    for method in ('Heartbeat', 'Claim', 'Complete', 'Submit', 'Snapshot', 'StartRollout', 'NodeDetails'):
        def invoke(data, ctx, name=method):
            return handler.call(name, data, ctx)
        methods[method] = grpc.unary_unary_rpc_method_handler(invoke, request_deserializer=decode, response_serializer=encode)
    srv.add_generic_rpc_handlers((grpc.method_handlers_generic_handler(SERVICE, methods),))
    credentials = grpc.ssl_server_credentials(((read(key), read(cert)),), root_certificates=read(ca), require_client_auth=True)
    bind = '0.0.0.0' if container_lab else '127.0.0.1'
    actual = srv.add_secure_port(f'{bind}:{port}', credentials)
    if not actual:
        raise RuntimeError('unable to bind local TLS listener')
    srv.start()
    return srv, actual


class Client:
    def __init__(self, target, ca, cert, key):
        credentials = grpc.ssl_channel_credentials(root_certificates=read(ca), private_key=read(key), certificate_chain=read(cert))
        self.channel = grpc.secure_channel(target, credentials, options=OPTIONS)

    def call(self, method, data=None, timeout=4):
        fn = self.channel.unary_unary(f'/{SERVICE}/{method}', request_serializer=encode, response_deserializer=decode)
        return fn(data or {}, timeout=timeout)

    def close(self):
        self.channel.close()
