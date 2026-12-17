"""Transactional, bounded rollout state machine for the dedicated lab."""
import json
import re
import uuid

from .config_policy import PROFILES, valid_config
from .packages import TARGETS as PACKAGE_TARGETS, valid_package

TARGETS = ('v1', 'v2', 'bad', *('config_'+p for p in PROFILES), *PACKAGE_TARGETS)
BASELINES = ('v1', 'v2')
INTERNAL_ACTIONS = frozenset(['release_probe', 'release_install_v1', 'release_install_v2', 'release_install_bad'])
ACTIVE = ('preflight', 'deploying', 'rolling_back')
QUEUE_TIMEOUT = 30


class Rollouts:
    def start_rollout(self, nodes, target, request_id):
        from .store import Conflict, Missing
        if target not in TARGETS or not 1 <= len(nodes) <= 8 or len(set(nodes)) != len(nodes):
            raise Conflict('choose 1–8 distinct deployment nodes and an approved target')
        with self.tx() as c:
            self._expire(c)
            self.advance_rollout(c)
            old = self.q(c, 'SELECT data FROM rollouts WHERE request_id=?', (request_id,)).fetchone()
            if old:
                r = json.loads(old['data'])
                if r['nodes'] != nodes or r['target'] != target:
                    raise Conflict('rollout request id reused with different parameters')
                return r['id']
            if self.active_rollout(c):
                raise Conflict('another rollout is active')
            config = target.startswith('config_')
            package = target in PACKAGE_TARGETS
            for node in nodes:
                n = self.q(c, 'SELECT n.last_seen,n.demo,d.enabled FROM nodes n LEFT JOIN deployment_nodes d ON n.id=d.node WHERE n.id=?', (node,)).fetchone()
                if not n:
                    raise Missing('node not enrolled')
                if not n['enabled'] or self.clock()-n['last_seen'] >= 5:
                    raise Conflict('all selected nodes must be online and explicitly deployment-enabled')
                if package:
                    p = self.q(c,'SELECT enabled FROM package_nodes WHERE node=?',(node,)).fetchone()
                    if not p or not p['enabled']:
                        raise Conflict('all selected nodes must opt into isolated package management')
                if config and not n['demo']:
                    raise Conflict('configuration requires the opted-in demo service')
                if self.q(c, "SELECT id FROM jobs WHERE node=? AND state IN ('queued','running')", (node,)).fetchone():
                    raise Conflict('selected node has pending work')
            r = {'id':uuid.uuid4().hex, 'nodes':nodes, 'target':target, 'kind':'package' if package else 'configuration' if config else 'release', 'state':'preflight', 'baseline':{}, 'touched':[], 'steps':[], 'current':[], 'created':self.clock(), 'ended':None}
            self.q(c, 'INSERT INTO rollouts VALUES (?,?,?,?,?)', (r['id'], request_id, r['state'], r['created'], json.dumps(r)))
            self.wave(c, r, 'preflight', [(n,'package_probe' if package else 'demo_config_probe' if config else 'release_probe') for n in nodes])
            self.save_rollout(c,r)
            return r['id']

    def active_rollout(self,c):
        row = self.q(c, "SELECT data FROM rollouts WHERE state IN ('preflight','deploying','rolling_back')").fetchone()
        return json.loads(row['data']) if row else None

    def save_rollout(self,c,r):
        self.q(c,'UPDATE rollouts SET state=?,data=? WHERE id=?',(r['state'],json.dumps(r,sort_keys=True),r['id']))

    def wave(self,c,r,phase,actions):
        r['state'] = phase
        r['current'] = []
        for node,action in actions:
            job = uuid.uuid4().hex
            # Reserved internal request namespace; activation is only available here.
            self.q(c,'INSERT INTO jobs(id,request_id,node,action,state,attempt,created) VALUES (?,?,?,?,?,?,?)',(job,'rollout-'+job,node,action,'queued',0,self.clock()))
            self.event(c,node,job,'queued',action)
            r['current'].append({'node':node,'action':action,'job_id':job})
            if phase == 'deploying' and node not in r['touched']:
                r['touched'].append(node)
        self.event(c,'fleet',r['id'],'rollout_'+phase,','.join(n for n,_ in actions))

    def finish(self,c,r,state):
        r['state']=state
        r['ended']=self.clock()
        r['duration_ms']=round((r['ended']-r['created'])*1000,2)
        self.event(c,'fleet',r['id'],'rollout_'+state)

    def advance_rollout(self,c):
        r=self.active_rollout(c)
        if not r:
            return
        # Bound time spent waiting for disconnected workers. Running jobs are
        # not cancelled mid-execution; the existing lease/fencing policy applies.
        for item in r['current']:
            j=self.q(c,'SELECT state,created FROM jobs WHERE id=?',(item['job_id'],)).fetchone()
            if j['state']=='queued' and self.clock()-j['created']>=QUEUE_TIMEOUT:
                self.q(c,"UPDATE jobs SET state='failed',ended=?,result=? WHERE id=?",(self.clock(),json.dumps({'error':'rollout queue deadline'}),item['job_id']))
                self.event(c,item['node'],item['job_id'],'queue_timeout')
        completed=[]
        for item in r['current']:
            j=self.q(c,'SELECT state,result FROM jobs WHERE id=?',(item['job_id'],)).fetchone()
            if j['state'] not in ('succeeded','failed'):
                return
            result=json.loads(j['result']) if j['result'] else {}
            config = r.get('kind')=='configuration'
            if r.get('kind')=='package':
                expected = None if item['action']=='package_probe' else item['action'].removeprefix('package_apply_')
                valid = j['state']=='succeeded' and valid_package(result,expected)
            elif config:
                expected = None if item['action']=='demo_config_probe' else item['action'].removeprefix('demo_config_apply_')
                valid = j['state']=='succeeded' and valid_config(result,expected)
            else:
                expected = None if item['action']=='release_probe' else item['action'].removeprefix('release_install_')
                valid = (j['state']=='succeeded' and result.get('healthy') is True and result.get('version') in (BASELINES if expected is None else (expected,)) and isinstance(result.get('sha256'),str) and re.fullmatch('[a-f0-9]{64}',result['sha256']) is not None)
            if valid and r['state']=='rolling_back':
                valid = result['sha256']==r['baseline'][item['node']]['sha256']
            completed.append({**item,'verified':valid,'result':result})
        r['steps'].append({'phase':r['state'],'jobs':completed})
        r['current']=[]
        success=all(x['verified'] for x in completed)
        config = r.get('kind')=='configuration'
        package = r.get('kind')=='package'
        target_action = 'package_apply_'+r['target'].removeprefix('package_') if package else 'demo_config_apply_'+r['target'].removeprefix('config_') if config else 'release_install_'+r['target']
        if r['state']=='preflight':
            if not success:
                self.finish(c,r,'preflight_failed')
            else:
                r['baseline']={x['node']:x['result'] for x in completed}
                self.wave(c,r,'deploying',[(r['nodes'][0],target_action)])
        elif r['state']=='deploying':
            if not success:
                self.wave(c,r,'rolling_back',[(n,('package_apply_'+r['baseline'][n]['version'] if package else 'demo_config_apply_'+r['baseline'][n]['profile'] if config else 'release_install_'+r['baseline'][n]['version'])) for n in r['touched']])
            else:
                remaining=[n for n in r['nodes'] if n not in r['touched']]
                if remaining:
                    self.wave(c,r,'deploying',[(n,target_action) for n in remaining[:2]])
                else:
                    self.finish(c,r,'succeeded')
        elif r['state']=='rolling_back':
            self.finish(c,r,'rolled_back' if success else 'rollback_failed')
        self.save_rollout(c,r)
