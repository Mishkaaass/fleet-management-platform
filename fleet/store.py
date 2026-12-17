"""Durable task state. SQLite is the offline reference; PostgreSQL is explicit opt-in.
Every mutation and its audit event commit together. A database-wide transaction
lock serializes this small lab; do not describe it as a high-throughput scheduler.
"""
import contextlib
import json
import secrets
import sqlite3
import time
import uuid
from .rollout import Rollouts
from .health import Monitoring, SCHEMA

from .diagnostics import DIAGNOSTICS
from .security_lab import ACTIONS as SECURITY_ACTIONS, valid_audit

ACTIONS = SECURITY_ACTIONS | DIAGNOSTICS | frozenset({"inventory", "disk", "demo_health", "demo_fail", "demo_recover", "release_probe", "demo_config_probe", "package_probe"})
MAX_ATTEMPTS = 3
LEASE_SECONDS = 12

class Conflict(Exception):
    pass

class Missing(Exception):
    pass

class Store(Rollouts, Monitoring):
    def __init__(self, path, postgres_dsn=None, clock=time.time, *, container_lab=False):
        self.path, self.dsn, self.clock = path, postgres_dsn, clock
        if postgres_dsn:
            import psycopg
            self.pg = psycopg
            from psycopg.conninfo import conninfo_to_dict
            info = conninfo_to_dict(postgres_dsn)
            allowed_hosts = ("database",) if container_lab else ("127.0.0.1", "localhost")
            allowed_addresses = (None,) if container_lab else (None, "127.0.0.1", "::1")
            if (info.get("dbname") != "fleet_lab" or info.get("user") != "fleet_app"
                    or info.get("host") not in allowed_hosts
                    or info.get("hostaddr") not in allowed_addresses):
                raise ValueError("use the dedicated fleet_lab database and fleet_app role on the configured lab network")
        with self.tx() as c:
            for sql in (
                "CREATE TABLE IF NOT EXISTS nodes (id TEXT PRIMARY KEY, last_seen DOUBLE PRECISION NOT NULL, demo INTEGER NOT NULL, auto_recover INTEGER NOT NULL)",
                "CREATE TABLE IF NOT EXISTS jobs (id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, node TEXT NOT NULL REFERENCES nodes(id), action TEXT NOT NULL, state TEXT NOT NULL, attempt INTEGER NOT NULL, created DOUBLE PRECISION NOT NULL, started DOUBLE PRECISION, ended DOUBLE PRECISION, lease_until DOUBLE PRECISION, token TEXT, result TEXT)",
                "CREATE INDEX IF NOT EXISTS fleet_jobs_pending ON jobs(node,state,created)",
                "CREATE INDEX IF NOT EXISTS fleet_jobs_history ON jobs(node,created)",
                "CREATE TABLE IF NOT EXISTS deployment_nodes (node TEXT PRIMARY KEY REFERENCES nodes(id), enabled INTEGER NOT NULL)",
                "CREATE TABLE IF NOT EXISTS security_nodes (node TEXT PRIMARY KEY REFERENCES nodes(id), enabled INTEGER NOT NULL)",
                "CREATE TABLE IF NOT EXISTS package_nodes (node TEXT PRIMARY KEY REFERENCES nodes(id), enabled INTEGER NOT NULL)",
                "CREATE TABLE IF NOT EXISTS rollouts (id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, state TEXT NOT NULL, created DOUBLE PRECISION NOT NULL, data TEXT NOT NULL)",
                SCHEMA,
                "CREATE TABLE IF NOT EXISTS audit (id TEXT PRIMARY KEY, ts DOUBLE PRECISION NOT NULL, node TEXT NOT NULL, job TEXT NOT NULL, event TEXT NOT NULL, detail TEXT NOT NULL)",
                "CREATE INDEX IF NOT EXISTS fleet_audit_history ON audit(node,ts)",
            ):
                self.q(c, sql)

    @contextlib.contextmanager
    def tx(self):
        if self.dsn:
            from psycopg.rows import dict_row
            c = self.pg.connect(self.dsn, row_factory=dict_row, connect_timeout=3)
        else:
            c = sqlite3.connect(self.path, timeout=10)
            c.row_factory = sqlite3.Row
        try:
            if self.dsn:
                self.q(c, "SELECT pg_advisory_xact_lock(617852930)")
            else:
                c.execute("PRAGMA foreign_keys=ON")
                c.execute("BEGIN IMMEDIATE")
            yield c
            c.commit()
        except BaseException:
            c.rollback()
            raise
        finally:
            c.close()

    def q(self, c, sql, args=()):
        return c.execute(sql.replace("?", "%s") if self.dsn else sql, args)

    def event(self, c, node, job, event, detail=""):
        self.q(c, "INSERT INTO audit VALUES (?,?,?,?,?,?)", (uuid.uuid4().hex, self.clock(), node, job, event, detail))

    def heartbeat(self, node, demo, auto, deployment=False, health=None, packages=False, security=False):
        if type(security) is not bool or (security and not (deployment and demo)):
            raise ValueError("security lab requires deployment and demo opt-in")
        if type(packages) is not bool or (packages and not (deployment and demo)):
            raise ValueError("package lab requires deployment and demo opt-in")
        if health is not None and (type(health) is not bool or not demo or not auto):
            raise ValueError("monitoring requires an opted-in demo worker")
        with self.tx() as c:
            existing = self.q(c, "SELECT id FROM nodes WHERE id=?", (node,)).fetchone()
            self.q(c, "INSERT INTO nodes VALUES (?,?,?,?) ON CONFLICT(id) DO UPDATE SET last_seen=excluded.last_seen,demo=excluded.demo,auto_recover=excluded.auto_recover", (node,self.clock(),int(demo),int(auto)))
            self.q(c,"INSERT INTO deployment_nodes VALUES (?,?) ON CONFLICT(node) DO UPDATE SET enabled=excluded.enabled",(node,int(deployment)))
            self.q(c,"INSERT INTO package_nodes VALUES (?,?) ON CONFLICT(node) DO UPDATE SET enabled=excluded.enabled",(node,int(packages)))
            self.q(c,"INSERT INTO security_nodes VALUES (?,?) ON CONFLICT(node) DO UPDATE SET enabled=excluded.enabled",(node,int(security)))
            if not existing:
                self.event(c,node,"","node_registered")
            if health is not None:
                self._expire(c)
                self.observe_demo(c, node, health)
            else:
                self.q(c, "UPDATE demo_monitor SET enabled=0 WHERE node=? AND enabled=1", (node,))

    def _submit(self, c, node, action, request_id):
        if request_id.startswith("rollout-"):
            raise Conflict("reserved request id")
        old = self.q(c, "SELECT id,node,action FROM jobs WHERE request_id=?", (request_id,)).fetchone()
        if old:
            if old["node"] != node or old["action"] != action:
                raise Conflict("request id reused with different parameters")
            self.event(c,node,old["id"],"duplicate_request",action)
            return old["id"]
        active = self.active_rollout(c)
        if active and node in active["nodes"]:
            raise Conflict("node reserved by active rollout")
        n = self.q(c,"SELECT demo FROM nodes WHERE id=?",(node,)).fetchone()
        if not n:
            raise Missing("node not enrolled")
        if action not in ACTIONS or (action.startswith("demo_") and not n["demo"]):
            raise Conflict("action not enabled for this node")
        if action in ("release_probe", "demo_config_probe"):
            dep = self.q(c, "SELECT enabled FROM deployment_nodes WHERE node=?", (node,)).fetchone()
            if not dep or not dep["enabled"]:
                raise Conflict("release observation not enabled for this node")
        if action in SECURITY_ACTIONS:
            sec = self.q(c,"SELECT enabled FROM security_nodes WHERE node=?",(node,)).fetchone()
            if not sec or not sec["enabled"]:
                raise Conflict("security lab not enabled for this node")
        if action == "package_probe":
            pkg = self.q(c,"SELECT enabled FROM package_nodes WHERE node=?",(node,)).fetchone()
            if not pkg or not pkg["enabled"]:
                raise Conflict("isolated package lab not enabled for this node")
        pending = self.q(c,"SELECT COUNT(*) AS n FROM jobs WHERE node=? AND state IN ('queued','running')",(node,)).fetchone()["n"]
        if pending >= 50:
            raise Conflict("node queue limit reached")
        job = uuid.uuid4().hex
        self.q(c,"INSERT INTO jobs(id,request_id,node,action,state,attempt,created) VALUES (?,?,?,?,?,?,?)",(job,request_id,node,action,"queued",0,self.clock()))
        self.event(c,node,job,"queued",action)
        return job

    def submit(self,node,action,request_id):
        if request_id.startswith("monitor-"):
            raise Conflict("reserved request id")
        with self.tx() as c:
            return self._submit(c,node,action,request_id)

    def _expire(self,c):
        now=self.clock()
        expired=self.q(c,"SELECT id,node,attempt FROM jobs WHERE state='running' AND lease_until<=?",(now,)).fetchall()
        for j in expired:
            terminal=j["attempt"]>=MAX_ATTEMPTS
            self.q(c,"UPDATE jobs SET state=?,ended=?,token=NULL,lease_until=NULL,result=? WHERE id=?",("failed" if terminal else "queued",now if terminal else None,json.dumps({"error":"lease expired"}) if terminal else None,j["id"]))
            self.event(c,j["node"],j["id"],"lease_exhausted" if terminal else "lease_expired")

    def claim(self,node):
        with self.tx() as c:
            self._expire(c)
            self.advance_rollout(c)
            # Exactly one in-flight job per identity; token is a fencing value.
            if self.q(c,"SELECT id FROM jobs WHERE node=? AND state='running'",(node,)).fetchone():
                return {}
            j=self.q(c,"SELECT id,action,attempt FROM jobs WHERE node=? AND state='queued' ORDER BY created,id LIMIT 1",(node,)).fetchone()
            if not j:
                return {}
            now=self.clock(); token=secrets.token_hex(24)
            self.q(c,"UPDATE jobs SET state='running',attempt=attempt+1,started=?,lease_until=?,token=? WHERE id=?",(now,now+LEASE_SECONDS,token,j["id"]))
            self.event(c,node,j["id"],"leased",str(j["attempt"]+1))
            return {"job_id":j["id"],"action":j["action"],"token":token,"attempt":j["attempt"]+1}

    def complete(self,node,job,token,ok,result):
        with self.tx() as c:
            self._expire(c)
            j=self.q(c,"SELECT * FROM jobs WHERE id=? AND node=?",(job,node)).fetchone()
            if not j or j["token"]!=token:
                raise Conflict("invalid or stale lease")
            if j["state"] in ("succeeded","failed"):
                return  # retry of the same accepted completion
            if j["state"]!="running":
                raise Conflict("job is not running")
            if ok and j["action"] in SECURITY_ACTIONS and not valid_audit(result):
                raise ValueError("invalid security observation")
            state="succeeded" if ok else "failed"
            self.q(c,"UPDATE jobs SET state=?,ended=?,result=?,lease_until=NULL WHERE id=?",(state,self.clock(),json.dumps(result,sort_keys=True),job))
            self.event(c,node,job,state)
            if ok and j["action"] in SECURITY_ACTIONS:
                self.event(c,node,job,"security_findings" if result["findings"] else "security_checks_passed",j["action"])
            # Only an explicit, enrolled demo worker can opt into this rule.
            n=self.q(c,"SELECT demo,auto_recover FROM nodes WHERE id=?",(node,)).fetchone()
            monitored=self.q(c,"SELECT enabled FROM demo_monitor WHERE node=?",(node,)).fetchone()
            if not (monitored and monitored["enabled"]) and ok and j["action"]=="demo_fail" and result.get("healthy") is False and n["demo"] and n["auto_recover"]:
                try:
                    self._submit(c,node,"demo_recover","auto-"+job)
                except Conflict:
                    self.event(c,node,job,"auto_recovery_blocked","queue limit")
                else:
                    self.event(c,node,job,"auto_recovery_requested")
            self.advance_rollout(c)

    @staticmethod
    def _public_job(row):
        j = dict(row)
        j["result"] = json.loads(j["result"]) if j["result"] else None
        j["duration_ms"] = round((j["ended"]-j["started"])*1000,2) if j["ended"] is not None and j["started"] is not None else None
        return j

    _JOB_FIELDS = "id,node,action,state,attempt,created,started,ended,result,request_id"

    def _latest_release(self, c, node):
        row = self.q(c, f"SELECT {self._JOB_FIELDS} FROM jobs WHERE node=? AND action IN ('release_probe','release_install_v1','release_install_v2','release_install_bad') AND state IN ('succeeded','failed') ORDER BY ended DESC,id LIMIT 1", (node,)).fetchone()
        return self._public_job(row) if row else None

    def _latest_config(self, c, node):
        row = self.q(c, f"SELECT {self._JOB_FIELDS} FROM jobs WHERE node=? AND action IN ('demo_config_probe','demo_config_apply_standard','demo_config_apply_responsive','demo_config_apply_conservative') AND state IN ('succeeded','failed') ORDER BY ended DESC,id LIMIT 1", (node,)).fetchone()
        return self._public_job(row) if row else None

    def _latest_package(self, c, node):
        # Keep this exact action catalog portable: psycopg treats a literal
        # percent in a parameterized statement as placeholder syntax, and LIKE
        # would also treat the underscore as a wildcard.
        row = self.q(c, f"SELECT {self._JOB_FIELDS} FROM jobs WHERE node=? AND action IN ('package_probe','package_apply_v1','package_apply_v2','package_apply_bad','package_apply_absent') AND state IN ('succeeded','failed') ORDER BY ended DESC,id LIMIT 1", (node,)).fetchone()
        return self._public_job(row) if row else None

    def _latest_security(self, c, node):
        row = self.q(c, f"SELECT {self._JOB_FIELDS} FROM jobs WHERE node=? AND action IN ('security_audit','security_drill','security_repair') AND state IN ('succeeded','failed') ORDER BY ended DESC,id LIMIT 1", (node,)).fetchone()
        return self._public_job(row) if row else None

    def node_details(self, node):
        """Bounded, persisted node-specific read model; no lease tokens or mutations."""
        with self.tx() as c:
            if not self.q(c, "SELECT id FROM nodes WHERE id=?", (node,)).fetchone():
                raise Missing("node not enrolled")
            recent = [self._public_job(x) for x in self.q(c, f"SELECT {self._JOB_FIELDS} FROM jobs WHERE node=? ORDER BY created DESC,id LIMIT 16", (node,)).fetchall()]
            latest = {}
            for action in ('inventory','disk','demo_health',*sorted(DIAGNOSTICS)):
                row = self.q(c, f"SELECT {self._JOB_FIELDS} FROM jobs WHERE node=? AND action=? AND state='succeeded' ORDER BY ended DESC,id LIMIT 1", (node,action)).fetchone()
                latest[action] = self._public_job(row) if row else None
            latest['release'] = self._latest_release(c,node)
            latest['config'] = self._latest_config(c,node)
            latest['package'] = self._latest_package(c,node)
            latest['security'] = self._latest_security(c,node)
            events = [dict(x) for x in self.q(c, "SELECT * FROM audit WHERE node=? ORDER BY ts DESC,id LIMIT 24", (node,)).fetchall()]
            counts = {x['state']:x['n'] for x in self.q(c,"SELECT state,COUNT(*) AS n FROM jobs WHERE node=? GROUP BY state",(node,)).fetchall()}
            return {'node':node,'jobs':recent,'latest':latest,'audit':events,'counts':counts,'server_time':self.clock()}

    def snapshot(self):
        with self.tx() as c:
            self._expire(c)
            self.advance_rollout(c)
            nodes=[dict(x) for x in self.q(c,"SELECT n.*,COALESCE(d.enabled,0) AS deployment,COALESCE(p.enabled,0) AS packages,COALESCE(s.enabled,0) AS security FROM nodes n LEFT JOIN deployment_nodes d ON n.id=d.node LEFT JOIN package_nodes p ON p.node=n.id LEFT JOIN security_nodes s ON s.node=n.id ORDER BY n.id").fetchall()]
            jobs=[dict(x) for x in self.q(c,"SELECT id,node,action,state,attempt,created,started,ended,result,request_id FROM jobs ORDER BY created DESC,id LIMIT 50").fetchall()]
            events=[dict(x) for x in self.q(c,"SELECT * FROM audit ORDER BY ts DESC,id LIMIT 80").fetchall()]
            now=self.clock()
            for n in nodes:
                n["online"]=now-n["last_seen"]<5
                rel=self._latest_release(c,n['id'])
                # Keep only the compact, measured version in the fleet-wide view.
                n['release_observation'] = {'version':rel['result'].get('version'), 'ended':rel['ended']} if rel and rel['result'] and isinstance(rel['result'].get('version'),str) else None
                pkg=self._latest_package(c,n['id'])
                n['package_observation'] = {'version':pkg['result'].get('debian_version'), 'ended':pkg['ended'], 'verified':pkg['state']=='succeeded' and pkg['result'].get('healthy') is True} if pkg and pkg['result'] and 'debian_version' in pkg['result'] else None
                sec=self._latest_security(c,n['id']) if n['security'] else None
                n['security_observation'] = sec
                cfg=self._latest_config(c,n['id'])
                n['config_observation'] = {'profile':cfg['result']['profile'], 'ended':cfg['ended']} if cfg and cfg['state']=='succeeded' and isinstance(cfg['result'].get('profile'),str) else None
            for j in jobs:
                j["result"]=json.loads(j["result"]) if j["result"] else None
                j["duration_ms"]=round((j["ended"]-j["started"])*1000,2) if j["ended"] is not None and j["started"] is not None else None
            counts={x["state"]:x["n"] for x in self.q(c,"SELECT state,COUNT(*) AS n FROM jobs GROUP BY state").fetchall()}
            rollouts=[json.loads(x["data"]) for x in self.q(c,"SELECT data FROM rollouts ORDER BY created DESC,id LIMIT 5").fetchall()]
            return {"monitor":self.monitor_snapshot(c,now),"rollouts":rollouts,"nodes":nodes,"jobs":jobs,"audit":events,"counts":counts,"database":"postgresql" if self.dsn else "sqlite","server_time":now}
