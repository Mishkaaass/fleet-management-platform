"""Opt-in local teaching scenarios over the real authenticated operator RPC.

No shell, Docker socket, arbitrary RPC method or path is accepted. Browser
targets must be members of the dedicated enrolled lab. One bounded run at a time.
"""
import copy
import secrets
import threading
import time
import uuid

import grpc
from .trace import Trace
from .config_policy import valid_config
from .rollout import TARGETS
from .packages import valid_package
from .diagnostics import TERMINAL, TEMPLATES, DIAGNOSTICS
from .security_lab import ACTIONS as SECURITY_ACTIONS, valid_audit

SCENARIOS = ('discovery', 'inventory', 'idempotency', 'recovery', 'deploy', 'rollback')
MAX_RUNS = 48
RECOVERY_COOLDOWN = 61


class ScenarioRejected(Exception):
    pass


class ScenarioFailed(Exception):
    pass


class Experience:
    def __init__(self, client, nodes, *, docker_shell=False, linux_sudo=False):
        if type(nodes) is not int or not 2 <= nodes <= 8:
            raise ValueError('expected 2 to 8 lab nodes')
        self.client = client
        self.docker_shell = bool(docker_shell)
        self.linux_sudo = bool(linux_sudo)
        self.milestones = {}
        self.nodes = tuple(f'node-{i:02}' for i in range(1, nodes+1))
        self.token = secrets.token_urlsafe(32)
        self.lock = threading.RLock()
        self.cancel = threading.Event()
        self.worker = None
        self.current = None
        self.history = []
        self.count = 0
        self.recovery_after = {}
        self.trace = None
        self.advance = threading.Event()

    def authorized(self, supplied):
        return isinstance(supplied, str) and supplied.isascii() and secrets.compare_digest(self.token, supplied)

    def state(self):
        with self.lock:
            return copy.deepcopy({'current': self.current, 'history': self.history,
                'runs_remaining': MAX_RUNS-self.count, 'recovery_wait_s': self._recovery_wait(self.nodes[0]),
                'recovery_wait_by_node': {n:self._recovery_wait(n) for n in self.nodes},
                'nodes': self.nodes, 'docker_shell': self.docker_shell, 'linux_sudo': self.linux_sudo,
                'milestones': self.milestones})

    def _recovery_wait(self, node):
        return max(0, int(self.recovery_after.get(node,0)-time.monotonic()+.999))

    def launch(self, scenario, guided=False):
        if type(scenario) is not str or scenario not in SCENARIOS:
            raise ValueError('choose an approved scenario')
        if type(guided) is not bool or (guided and scenario not in ('inventory','idempotency')):
            raise ValueError('guided mode is only available for inventory and duplicate requests')
        return self._launch(scenario, guided, None)

    def launch_task(self, node, action):
        if type(node) is not str or node not in self.nodes or type(action) is not str or action not in ('inventory', 'disk', 'health', 'release', 'inspect', 'recovery', *TERMINAL):
            raise ValueError('choose an enrolled node and approved lab action')
        return self._launch('node_'+action, False, node)

    def launch_plan(self, plan):
        """Only bounded, explicitly selected demo actions; no arbitrary targets."""
        if type(plan) is not dict:
            raise ValueError('invalid work order')
        if plan.get('kind') == 'change' and set(plan) in ({'kind','nodes','target'},{'kind','nodes','target','delay_s'}):
            if type(plan.get('delay_s',0)) is not int or plan.get('delay_s',0) not in (0,10,30):
                raise ValueError('choose an approved maintenance start delay')
            nodes, target = plan['nodes'], plan['target']
            if (type(nodes) is not list or not 1 <= len(nodes) <= len(self.nodes)
                or any(type(n) is not str or n not in self.nodes for n in nodes)
                or len(set(nodes)) != len(nodes) or type(target) is not str or target not in TARGETS):
                raise ValueError('select one or more enrolled nodes, canary first, and an approved change')
            return self._launch('planned_change', True, None, copy.deepcopy(plan))
        if plan.get('kind') == 'diagnostics' and set(plan) == {'kind','nodes','template'}:
            nodes, template = plan['nodes'], plan['template']
            if (type(nodes) is not list or not 1 <= len(nodes) <= len(self.nodes)
                or any(type(n) is not str or n not in self.nodes for n in nodes)
                or len(set(nodes)) != len(nodes) or type(template) is not str or template not in TEMPLATES):
                raise ValueError('select enrolled nodes and an approved read-only runbook')
            return self._launch('bulk_diagnostics', False, None, copy.deepcopy(plan))
        if plan.get('kind') == 'security' and set(plan) == {'kind','nodes','operation'}:
            nodes, operation = plan['nodes'], plan['operation']
            if (type(nodes) is not list or not 1 <= len(nodes) <= len(self.nodes)
                or any(type(n) is not str or n not in self.nodes for n in nodes)
                or len(set(nodes)) != len(nodes) or type(operation) is not str
                or operation not in ('audit','drill','repair')
                or (operation != 'audit' and len(nodes) != 1)):
                raise ValueError('choose enrolled nodes; drill and repair require exactly one node')
            return self._launch('security_audit' if operation=='audit' else 'planned_security',
                                operation!='audit', nodes[0] if len(nodes)==1 else None, copy.deepcopy(plan))
        if plan.get('kind') == 'incident' and set(plan) == {'kind','node'}:
            node = plan['node']
            if type(node) is not str or node not in self.nodes:
                raise ValueError('select one enrolled demo node')
            return self._launch('planned_incident', True, node, copy.deepcopy(plan))
        raise ValueError('invalid work order')

    def _launch(self, scenario, guided, target, plan=None):
        with self.lock:
            if self.cancel.is_set() or (self.worker and self.worker.is_alive()):
                raise ScenarioRejected('A scenario is already running or the session is closing.')
            if self.count >= MAX_RUNS:
                raise ScenarioRejected('Session run limit reached. Restart the lab for a fresh session.')
            recovery_node = target or self.nodes[0]
            is_recovery = scenario in ('recovery','node_recovery','planned_incident')
            if is_recovery and self._recovery_wait(recovery_node):
                raise ScenarioRejected('Recovery safety cooldown active. Try another scenario.')
            if self.current:
                self.history.insert(0, self.current)
                self.history = self.history[:8]
            self.count += 1
            self.trace = Trace()
            self.current = {'id': uuid.uuid4().hex, 'scenario': scenario, 'state': 'running',
                            'started': time.time(), 'steps': [], 'evidence': None, 'duration_ms': None,
                            'trace': self.trace.export(), 'guided': guided, 'gate': None, 'target_node': target, 'plan': plan, 'review': None, 'review_decision': None}
            if is_recovery:
                self.recovery_after[recovery_node] = time.monotonic()+RECOVERY_COOLDOWN
            self.worker = threading.Thread(target=self._run, args=(scenario,), name='fleet-scenario', daemon=True)
            self.worker.start()
            return self.current['id']

    def continue_run(self, run_id):
        with self.lock:
            if self.cancel.is_set() or not self.current or self.current['id'] != run_id or not self.current['gate']:
                raise ScenarioRejected('No matching guided checkpoint is waiting.')
            if self.current['gate'] in ('change_review','incident_review','security_review'):
                self.current['review_decision']='approved'
            self.current['gate'] = None
            self.advance.set()

    def reject_plan(self, run_id):
        with self.lock:
            if not self.cancel.is_set() and self.current and self.current['id']==run_id and self.current.get('maintenance_waiting'):
                self.current['maintenance_cancelled']=True
                return
            if self.cancel.is_set() or not self.current or self.current['id']!=run_id or self.current['gate'] not in ('change_review','incident_review','security_review'):
                raise ScenarioRejected('No matching work order is awaiting approval.')
            self.current['review_decision']='rejected'
            self.current['gate']=None
            self.advance.set()

    def _gate(self, key):
        if not self.current['guided']:
            return
        self.advance.clear()
        with self.lock:
            self.current['gate'] = key
        end = time.monotonic()+(180 if key in ('change_review','incident_review','security_review') else 90)
        try:
            while time.monotonic() < end:
                self._check_cancel()
                if self.advance.wait(.15):
                    self._check_cancel()
                    return
            raise ScenarioFailed('Guided checkpoint timed out; completed jobs are retained.')
        finally:
            with self.lock:
                self.current['gate'] = None

    def close(self):
        self.cancel.set()
        self.advance.set()
        with self.lock:
            worker = self.worker
        if worker:
            worker.join(timeout=7)
            if worker.is_alive():
                raise RuntimeError('scenario worker did not stop before lab cleanup')

    def _step(self, title, detail, data=None):
        with self.lock:
            self.current['steps'].append({'ts': time.time(), 'title': title, 'detail': detail, 'data': data})

    def _check_cancel(self):
        if self.cancel.is_set():
            raise ScenarioFailed('Session ended before the scenario completed.')

    def _rpc(self, method, data=None):
        self._check_cancel()
        return self.client.call(method, data, timeout=2)

    def _snapshot(self):
        snapshot = self._rpc('Snapshot')
        with self.lock:
            self.trace.observe(snapshot)
            self.current['trace'] = self.trace.export()
        return snapshot

    def _until(self, check, seconds=45):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            self._check_cancel()
            try:
                result = check(self._snapshot())
                if result is not None and result is not False:
                    return result
            except grpc.RpcError:
                pass
            self.cancel.wait(.15)
        raise ScenarioFailed('Timed out waiting for controller evidence; inspect the live task and audit records.')

    def _submit(self, node, action, rid=None):
        req = {'node': node, 'action': action, 'request_id': rid or uuid.uuid4().hex}
        return self._rpc('Submit', req)['job_id']

    @staticmethod
    def _require(ok, message):
        if not ok:
            raise ScenarioFailed(message)

    def _job(self, job_id):
        job = self._until(lambda s: next((j for j in s['jobs'] if j['id']==job_id and j['state'] in ('succeeded','failed')), None))
        self._require(job['state']=='succeeded', 'Controller reported a failed job: '+job_id)
        return job

    def _preflight(self):
        snap = self._snapshot()
        self._require(set(n['id'] for n in snap['nodes'] if n['online'])==set(self.nodes), 'Not all dedicated lab agents are online.')
        self._require(not any(j['state'] in ('queued','running') for j in snap['jobs']), 'Controller has pending jobs; let them finish first.')
        self._require(not any(r['ended'] is None for r in snap['rollouts']), 'An existing rollout is active.')
        self._step('Connected to the real controller', 'Authenticated Snapshot returned the expected online nodes and idle task queue.', {'database':snap['database'],'nodes':list(self.nodes)})

    def _inventory(self):
        jobs=[]
        for node in self.nodes:
            jid=self._submit(node,'inventory')
            self._step('Inventory submitted', 'Controller accepted a task for '+node, {'job_id':jid,'node':node})
            job=self._job(jid)
            self._require(job['result'].get('os')=='linux','Expected Linux inventory result.')
            jobs.append({'job_id':jid,'node':node,'result':job['result']})
            self._step('Agent reported real inventory', 'Fixed Go helper read local system information and returned JSON.', jobs[-1])
            if node == self.nodes[0]:
                self._gate('inventory')
        jid=self._submit(self.nodes[1],'disk')
        disk=self._job(jid)
        self._require('available_bytes' in disk['result'],'Disk evidence missing.')
        self._step('Disk inspection verified', 'Read-only filesystem statistics returned by the second agent.', {'job_id':jid,'node':self.nodes[1],'result':disk['result']})
        return {'inventory':jobs,'disk':disk['result'],'disk_job_id':jid}

    def _idempotency(self):
        rid=uuid.uuid4().hex
        a=self._submit(self.nodes[0],'inventory',rid)
        self._step('First request accepted','A stable request ID was recorded.',{'request_id':rid,'job_id':a})
        if self.current['guided']:
            self._job(a)
            self._gate('idempotency')
        b=self._submit(self.nodes[0],'inventory',rid)
        self._require(a==b,'Duplicate submission did not return the original job ID.')
        self._step('Duplicate request accepted without duplicate work','Same node, action and request ID returned the original job ID.',{'first_job_id':a,'second_job_id':b})
        j=self._job(a)
        matched=[x for x in self._snapshot()['jobs'] if x['request_id']==rid]
        self._require(len(matched)==1 and j['attempt']==1,'Expected exactly one visible record and one execution attempt.')
        self._step('Single execution verified','Controller records confirm one job and one execution attempt.',{'job_id':a,'visible_matching_jobs':len(matched),'attempt':j['attempt']})
        return {'request_id':rid,'first_job_id':a,'second_job_id':b,'visible_matching_jobs':len(matched),'attempt':j['attempt']}

    def _recover(self):
        node=self.current['target_node'] or self.nodes[0]
        def monitor(s):return next((m for m in s['monitor'] if m['node']==node and m['enabled']),None)
        self._until(lambda s: (m if (m:=monitor(s)) and m['fresh'] and m['healthy'] is True and m['state']=='healthy' else None),seconds=12)
        before=self._snapshot()
        old={j['id'] for j in before['jobs'] if j['action']=='demo_recover'}
        old_events={e['id'] for e in before['audit']}
        self._step('Healthy baseline observed','The opted-in demo worker is healthy before fault injection.')
        # Cooldown anchored again just before injection, not before preflight.
        with self.lock:self.recovery_after[node]=time.monotonic()+RECOVERY_COOLDOWN
        start=time.monotonic()
        fault=self._job(self._submit(node,'demo_fail'))
        self._require(fault['result'].get('healthy') is False and fault['result'].get('stopped') is True,'No verified stopped worker.')
        self._step('Real worker stopped','Only the dedicated demo service on '+node+' was stopped.',{'job_id':fault['id'],'result':fault['result']})
        def resolved(s):
            m=monitor(s)
            jobs=[j for j in s['jobs'] if j['node']==node and j['action']=='demo_recover' and j['id'] not in old and j['state']=='succeeded']
            if not m or not m['fresh'] or m['state']!='healthy' or m['incident_started'] is not None or not jobs:return None
            events=[e for e in s['audit'] if e['id'] not in old_events and e['node']==node]
            for j in jobs:
                if {'monitor_recovery_requested','monitor_resolved'}<={e['event'] for e in events if e['job']==j['id']} and any(e['event']=='monitor_incident_opened' for e in events):
                    return (m,j,events)
        m,j,events=self._until(resolved)
        self._require(j['result'].get('healthy') is True and j['result'].get('restarted') is True and not any(e['event']=='auto_recovery_requested' for e in events),'Health-based recovery proof incomplete.')
        elapsed=round((time.monotonic()-start)*1000,2)
        self._step('Policy detected and remediated incident','A new monitor-generated recovery job restarted the worker; subsequent probes resolved the incident.',{'job_id':j['id'],'result':j['result'],'detection_to_resolution_ms':m['last_recovery_ms'],'events':[e['event'] for e in events if e['event'].startswith('monitor_')]})
        proof=self._job(self._submit(node,'demo_health'))
        self._require(proof['result'].get('healthy') is True,'Final explicit health probe failed.')
        self._step('Final health verified','A separate explicit health task confirms that the restarted worker responds.',{'job_id':proof['id'],'result':proof['result']})
        return {'node':node,'fault_job_id':fault['id'],'recovery_job_id':j['id'],'health_job_id':proof['id'],'real_transition':'healthy -> stopped -> healthy','detection_to_resolution_ms':m['last_recovery_ms'],'fault_to_observed_resolution_ms':elapsed,'health':True}

    def _rollout(self,target,nodes=None):
        nodes=tuple(nodes) if nodes is not None else self.nodes
        rid=self._rpc('StartRollout',{'nodes':list(nodes),'target':target,'request_id':uuid.uuid4().hex})['rollout_id']
        self._step('Rollout accepted','The controller owns preflight, canary, batches and rollback. The browser cannot activate an artifact directly.',{'rollout_id':rid,'target':target})
        seen=0
        def progress(s):
            nonlocal seen
            r=next((x for x in s['rollouts'] if x['id']==rid),None)
            if not r:return None
            for wave in r['steps'][seen:]:
                self._step('Observed '+wave['phase'].replace('_',' ')+' wave','Controller persisted these verification results.',wave)
            seen=len(r['steps'])
            return r if r['ended'] is not None else None
        r=self._until(progress,seconds=100)
        if target not in ('bad','package_bad'):
            self._require(r['state']=='succeeded' and r['touched']==list(nodes),'Healthy rollout did not verify every selected node.')
            sizes=[len(w['jobs']) for w in r['steps'] if w['phase']=='deploying']
            self._require(sizes==[1]+[min(2,len(nodes)-i) for i in range(1,len(nodes),2)],'Unexpected progressive deployment wave sizes.')
            self._step('All selected nodes verified','Every deployment wave passed its version and health checks.',{'rollout_id':rid,'wave_sizes':sizes,'duration_ms':r['duration_ms']})
            return {'rollout_id':rid,'target':target,'state':r['state'],'wave_sizes':sizes,'duration_ms':r['duration_ms'],'verified_nodes':r['touched']}
        self._require(r['state']=='rolled_back' and r['touched']==[nodes[0]],'Bad release did not stop at the canary and roll back.')
        rollback=[j for w in r['steps'] if w['phase']=='rolling_back' for j in w['jobs']]
        self._require(len(rollback)==1 and rollback[0]['verified'] and rollback[0]['result']==r['baseline'][nodes[0]],'Exact baseline digest restoration not verified.')
        self._step('Bad canary contained and exact baseline restored','No other node was scheduled for bad activation. Rollback version, health and SHA-256 match preflight.',{'rollout_id':rid,'before':r['baseline'][nodes[0]],'after':rollback[0]['result'],'untouched_nodes':list(nodes[1:])})
        return {'rollout_id':rid,'target':target,'state':r['state'],'touched_nodes':r['touched'],'untouched_nodes':list(nodes[1:]),'before':r['baseline'][nodes[0]],'after':rollback[0]['result'],'duration_ms':r['duration_ms'],'exact_digest_restored':True}

    def _measure(self, node, action):
        self._check_cancel()
        jid = self._submit(node, action)
        self._step('Node task submitted', 'Controller accepted '+action+' for '+node, {'node':node,'job_id':jid,'action':action})
        job = self._job(jid)
        result = job['result']
        checks = {
            'inventory': lambda:result.get('os')=='linux' and result.get('logical_cpus',0)>0,
            'disk': lambda:result.get('total_bytes',0)>0 and 0<=result.get('available_bytes',-1)<=result['total_bytes'],
            'demo_health': lambda:type(result.get('healthy')) is bool,
            'demo_config_probe': lambda:valid_config(result),
            'package_probe': lambda:valid_package(result),
            'release_probe': lambda:result.get('healthy') is True and result.get('version') in ('v1','v2') and isinstance(result.get('sha256'),str) and len(result['sha256'])==64,
        }
        if action in SECURITY_ACTIONS:
            self._require(valid_audit(result), 'Security evidence missing or invalid.')
        elif action in DIAGNOSTICS:
            self._require(isinstance(result.get('command'),str) and isinstance(result.get('output'),str) and bool(result['output']), 'Required diagnostic output missing.')
        else:
            self._require(checks[action](), 'Required node evidence missing.')
        self._step('Node result verified', 'Agent returned the requested data for '+node, {'node':node,'job_id':jid,'result':result})
        return {'node':node,'action':action,'job_id':jid,'result':result}

    def _inspect(self, node):
        return {'node':node,'measurements':{action:self._measure(node,action) for action in ('inventory','disk','demo_health','release_probe','demo_config_probe')}}

    def _discover(self):
        snap=self._snapshot()
        enabled={n['id'] for n in snap['nodes'] if n.get('packages')}
        security={n['id'] for n in snap['nodes'] if n.get('security')}
        observations=[]
        for node in self.nodes:
            item=self._inspect(node)
            if node in enabled:item['measurements']['package_probe']=self._measure(node,'package_probe')
            if node in security:item['measurements']['security_audit']=self._measure(node,'security_audit')
            observations.append(item)
        return {'nodes':observations}

    def _node_task(self, action):
        node = self.current['target_node']
        if action in TERMINAL:return self._measure(node,TERMINAL[action])
        if action=='inspect':return self._inspect(node)
        if action=='recovery':return self._recover()
        return self._measure(node, {'health':'demo_health','release':'release_probe'}.get(action,action))

    def _observe_fleet(self):
        """Explicit independent probes, not cached UI state or a success flag."""
        out={}
        for node in self.nodes:
            release=self._measure(node,'release_probe')
            health=self._measure(node,'demo_health')
            self._require(health['result']['healthy'] is True,
                          'Demo service unhealthy on '+node+'; work order cannot be verified.')
            config=self._measure(node,'demo_config_probe')
            out[node]={'release':release,'health':health,'config':config}
        return out

    @staticmethod
    def _identity(measurement):
        r=measurement['release']['result']
        return (r['version'],r['sha256'])

    def _planned(self, scenario):
        plan=self.current['plan']
        self._preflight()
        package=plan.get('target','').startswith('package_')
        if package:
            self._require(all(n.get('packages') for n in self._snapshot()['nodes']), 'Every enrolled node needs the isolated dpkg lab capability.')
        before=self._observe_fleet()
        if package:
            for node in self.nodes:before[node]['package']=self._measure(node,'package_probe')
        with self.lock:
            self.current['review']={'before':before,'plan':plan,'expires_in_s':180}
        self._step('Baseline collected','Independent release and demo-service probes completed for every enrolled node. No change has been requested.',{'nodes':list(before)})
        self._gate('change_review' if scenario=='planned_change' else 'incident_review')
        self._check_cancel()
        if self.current['review_decision']!='approved':
            raise ScenarioFailed('Operator rejected the plan; only read-only measurements were submitted.')
        delay=plan.get('delay_s',0)
        if delay:
            deadline=time.monotonic()+delay
            with self.lock:
                self.current.update(maintenance_not_before=time.time()+delay,maintenance_waiting=True,maintenance_cancelled=False)
            self._step('Waiting for approved maintenance start','No mutation is queued before this short session-local delay.',{'delay_s':delay})
            try:
                while time.monotonic()<deadline:
                    self._check_cancel()
                    with self.lock:
                        if self.current.get('maintenance_cancelled'):raise ScenarioFailed('Maintenance cancelled before start; only read-only jobs were submitted.')
                    self.cancel.wait(min(.2,max(0,deadline-time.monotonic())))
                with self.lock:
                    if self.current.get('maintenance_cancelled'):raise ScenarioFailed('Maintenance cancelled before start; only read-only jobs were submitted.')
                    self.current['maintenance_waiting']=False
                self._check_cancel()
            finally:
                with self.lock:self.current['maintenance_waiting']=False
        self._preflight()
        # Re-measure after the approval wait. A stale reviewed baseline is not authorization to change a different state.
        confirmed=self._observe_fleet()
        self._require(all(self._identity(before[n])==self._identity(confirmed[n]) and before[n]['config']['result']==confirmed[n]['config']['result'] for n in self.nodes),'Release state changed while approval was pending; prepare a fresh work order.')
        if package:
            for node in self.nodes:confirmed[node]['package']=self._measure(node,'package_probe')
            self._require(all(before[n]['package']['result']==confirmed[n]['package']['result'] for n in self.nodes),'Package state changed after review; prepare a fresh work order.')
        self._step('Approval and fresh baseline verified','Operator approved this exact scope; read-only probes rechecked the reviewed release identities.')
        if scenario=='planned_change':
            outcome=self._rollout(plan['target'],plan['nodes'])
        else:
            outcome=self._recover()
        after=self._observe_fleet()
        if package:
            for node in self.nodes:after[node]['package']=self._measure(node,'package_probe')
        scoped=set(plan['nodes'] if scenario=='planned_change' else [plan['node']])
        comparisons={}
        for node in self.nodes:
            old,new=self._identity(before[node]),self._identity(after[node])
            target=plan.get('target')
            expected_change=scenario=='planned_change' and target in ('v1','v2') and node in scoped
            old_config,new_config=before[node]['config']['result'],after[node]['config']['result']
            expected_config=target.removeprefix('config_') if scenario=='planned_change' and target.startswith('config_') and node in scoped else None
            ok=(new[0]==target if expected_change else old==new) and (valid_config(new_config,expected_config) if expected_config else old_config==new_config)
            comparisons[node]={'in_scope':node in scoped,'before_version':old[0],'after_version':new[0],
                'before_sha256':old[1],'after_sha256':new[1],'digest_unchanged':old[1]==new[1],
                'after_healthy':after[node]['health']['result']['healthy'],'verified':ok,
                'before_job_id':before[node]['release']['job_id'],'after_job_id':after[node]['release']['job_id'],
                'after_health_job_id':after[node]['health']['job_id'], 'before_config':old_config, 'after_config':new_config, 'config_job_id':after[node]['config']['job_id']}
        if package:
            for node in self.nodes:
                old=before[node]['package']['result'];new=after[node]['package']['result']
                expected=plan['target'].removeprefix('package_')
                ok=valid_package(new,expected) if node in scoped and expected!='bad' else new==old
                comparisons[node].update(before_package=old,after_package=new,package_job_id=after[node]['package']['job_id'],verified=comparisons[node]['verified'] and ok)
        self._require(all(x['verified'] for x in comparisons.values()),'Post-operation independent fleet measurements do not match the approved plan.')
        self._step('Independent fleet verification complete','Compared measured release identity before and after on every node, and explicitly probed each demo service.',{'verified_nodes':list(comparisons)})
        return {'plan':plan,'before':before,'after':after,'outcome':outcome,'comparisons':comparisons}

    def _bulk_diagnostics(self):
        plan=self.current['plan']
        # Read-only jobs, with explicit scope and no implicit all-fleet requirement.
        snap=self._snapshot()
        self._require(set(plan['nodes']) <= {n['id'] for n in snap['nodes'] if n['online']}, 'A selected node is offline.')
        self._require(not (snap['counts'].get('queued',0) or snap['counts'].get('running',0)), 'Controller has pending jobs.')
        self._require(not any(r['ended'] is None for r in snap['rollouts']), 'An existing rollout is active.')
        results={}
        for node in plan['nodes']:
            results[node]={action:self._measure(node,action) for action in TEMPLATES[plan['template']]}
        return {'plan':plan,'results':results,'jobs_verified':sum(map(len,results.values()))}

    def _security(self, scenario):
        plan=self.current['plan']
        selected=plan['nodes']
        operation=plan['operation']
        snap=self._snapshot()
        eligible={n['id'] for n in snap['nodes'] if n['online'] and n.get('security')}
        scope=selected if operation=='audit' else list(self.nodes)
        self._require(set(scope)<=eligible, 'All requested agents must be online and explicitly opted in to the security lab.')
        self._require(not (snap['counts'].get('queued',0) or snap['counts'].get('running',0)), 'Controller has pending jobs.')
        self._require(not any(r['ended'] is None for r in snap['rollouts']), 'An existing rollout is active.')
        before={n:self._measure(n,'security_audit') for n in scope}
        if operation=='audit':
            return {'plan':plan,'observations':before,'finding_count':sum(len(e['result']['findings']) for e in before.values())}
        node=selected[0]
        result=before[node]['result']
        self._require(result['policy_baseline'] == (operation=='drill'),
                      'Drill needs the expected fixture; repair needs an observed fixture deviation.')
        with self.lock:
            self.current['review']={'before':before,'plan':plan,'expires_in_s':180}
        self._step('Security baseline measured','Review the fixed local fixture, hashes and permissions. No change has been requested.',{'node':node,'operation':operation})
        self._gate('security_review')
        self._check_cancel()
        self._require(self.current['review_decision']=='approved','Operator rejected the exercise; no mutation was submitted.')
        fresh={n:self._measure(n,'security_audit') for n in scope}
        self._require(all(fresh[n]['result']==before[n]['result'] for n in scope),'Security observations changed after review; prepare a fresh plan.')
        mutation=self._measure(node,'security_'+operation)
        after={n:self._measure(n,'security_audit') for n in scope}
        self._require(all(after[n]['result']==before[n]['result'] for n in scope if n!=node),'An unselected node observation changed.')
        observed=after[node]['result']
        self._require(observed==mutation['result'],'Independent post-change audit differs from mutation result.')
        # Never mark unrelated findings as fixed. Only the two fixed fixture
        # properties may change; release/key/privilege observations must match.
        unchanged_fields=set(result)-{'policy_sha256','policy_mode','policy_baseline','findings','status'}
        self._require(all(observed.get(k)==result.get(k) for k in unchanged_fields),'Unrelated security observations changed.')
        if operation=='drill':
            self._require(not observed['policy_baseline'] and {'policy_digest_mismatch','policy_permissions'}<=set(observed['findings']), 'The harmless fixture change was not independently detected.')
        else:
            self._require(observed['policy_baseline'] and not any(f.startswith('policy_') for f in observed['findings']), 'Fixture restoration was not independently verified.')
        self._step('Security evidence verified','Selected fixture measured after the change; every unselected agent observation is unchanged.',{'node':node,'findings':observed['findings'],'audit_job_id':after[node]['job_id']})
        return {'plan':plan,'before':before,'mutation':mutation,'after':after,'unselected_unchanged':True}

    def _record_milestone(self, scenario, result):
        key = None
        if scenario=='discovery':key='discover'
        elif scenario.startswith('node_terminal_'):key='console'
        elif scenario=='bulk_diagnostics':key='runbook'
        elif scenario=='security_audit' and set(result['plan']['nodes'])==set(self.nodes):key='security_audit'
        elif scenario=='planned_security':key='security_'+result['plan']['operation']
        elif scenario=='planned_change':
            target=result['plan']['target']
            if target=='v2' and set(result['plan']['nodes'])==set(self.nodes):key='update'
            elif target=='v1':key='downgrade'
            elif target=='bad':key='rollback'
            elif target.startswith('config_') and len(result['plan']['nodes'])==1:key='configuration'
            elif target=='package_v1':key='package_install'
            elif target=='package_v2':key='package_update'
            elif target=='package_bad':key='package_rollback'
            elif target=='package_absent':key='package_remove'
        elif scenario in ('planned_incident','node_recovery','recovery'):key='recovery'
        elif scenario=='idempotency':key='idempotency'
        if key:self.milestones[key]={'run_id':self.current['id'],'scenario':scenario,'verified_at':time.time()}

    def _run(self, scenario):
        started=time.monotonic()
        result=None; state='failed'
        try:
            if scenario in ('security_audit','planned_security'):
                result=self._security(scenario);state='verified';return
            if scenario=='bulk_diagnostics':
                result=self._bulk_diagnostics();state='verified';return
            if scenario in ('planned_change','planned_incident'):
                result=self._planned(scenario)
                state='verified'
                return
            if scenario.startswith('node_'):
                snap=self._snapshot()
                self._require(any(n['id']==self.current['target_node'] and n['online'] for n in snap['nodes']), 'Selected node is offline.')
                self._require(not any(j['state'] in ('queued','running') for j in snap['jobs']), 'Controller has pending jobs; let them finish first.')
                self._require(not any(r['ended'] is None for r in snap['rollouts']), 'An existing rollout is active.')
                result=self._node_task(scenario.removeprefix('node_'))
                state='verified'
                return
            self._preflight()
            handlers={'discovery':self._discover,'inventory':self._inventory,'idempotency':self._idempotency,'recovery':self._recover,'deploy':lambda:self._rollout('v2'),'rollback':lambda:self._rollout('bad')}
            result=handlers[scenario]()
            state='verified'
        except ScenarioFailed as exc:
            self._step('Scenario not verified',str(exc))
        except grpc.RpcError as exc:
            self._step('Controller refused or unavailable','RPC status: '+exc.code().name)
        except Exception:
            self._step('Scenario not verified','Unexpected lab error; inspect controller and task records.')
        finally:
            # Final observer snapshot is evidence only; a failed read never
            # changes a scenario verdict already supported by the controller.
            if not self.cancel.is_set():
                try:
                    self._snapshot()
                except Exception:
                    with self.lock:
                        self.trace.error = True
                        self.current['trace'] = self.trace.export()
            with self.lock:
                self.current.update(state=state,evidence=result,duration_ms=round((time.monotonic()-started)*1000,2))
                if state=='verified':self._record_milestone(scenario,result)
