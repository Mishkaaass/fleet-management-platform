"""Bounded, opt-in remediation of the dedicated demo worker only.

Health observations are agent-reported, not independent external checks.
All state changes and job scheduling share the Store transaction.
"""
import uuid

FAILURE_SAMPLES = 2
HEALTHY_SAMPLES = 2
RETRY_DELAY = 2.0
MAX_RECOVERIES = 2
WINDOW_SECONDS = 60.0

SCHEMA = """CREATE TABLE IF NOT EXISTS demo_monitor (
 node TEXT PRIMARY KEY REFERENCES nodes(id), enabled INTEGER NOT NULL,
 healthy INTEGER NOT NULL, streak INTEGER NOT NULL, observed DOUBLE PRECISION NOT NULL,
 state TEXT NOT NULL, incident_started DOUBLE PRECISION, attempts INTEGER NOT NULL,
 last_request DOUBLE PRECISION, job TEXT, last_recovery_ms DOUBLE PRECISION,
 window_started DOUBLE PRECISION NOT NULL, window_count INTEGER NOT NULL
)"""


class Monitoring:
    def observe_demo(self, c, node, healthy):
        from .store import Conflict
        now = self.clock()
        old = self.q(c, 'SELECT * FROM demo_monitor WHERE node=?', (node,)).fetchone()
        if old is None:
            self.q(c, 'INSERT INTO demo_monitor VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)',
                   (node, 1, int(healthy), 1 if healthy else -1, now,
                    'healthy' if healthy else 'suspect', None, 0, None, None, None, now, 0))
            return
        m = dict(old)
        streak = m['streak'] if m['enabled'] and now - m['observed'] < 5 else 0
        m.update(enabled=1, healthy=int(healthy), observed=now,
                 streak=min(HEALTHY_SAMPLES, max(0, streak)+1) if healthy else max(-FAILURE_SAMPLES, min(0, streak)-1))
        # Fixed window anchored to first automatic request, not health flaps.
        if now - m['window_started'] >= WINDOW_SECONDS:
            m.update(window_started=now, window_count=0)
        pending = False
        if m['job']:
            j = self.q(c, 'SELECT state FROM jobs WHERE id=?', (m['job'],)).fetchone()
            pending = bool(j and j['state'] in ('queued', 'running'))
        if healthy:
            if m['incident_started'] is not None and m['streak'] >= HEALTHY_SAMPLES and not pending:
                m['last_recovery_ms'] = round(max(0, now-m['incident_started'])*1000, 2)
                self.event(c, node, m['job'] or '', 'monitor_resolved')
                m.update(state='healthy', incident_started=None, attempts=0, job=None, last_request=None)
            else:
                m['state'] = 'healthy' if m['incident_started'] is None else 'verifying'
        elif m['streak'] > -FAILURE_SAMPLES:
            m['state'] = 'suspect' if m['incident_started'] is None else 'verifying'
        else:
            if m['incident_started'] is None:
                m.update(incident_started=now, attempts=0, job=None, last_request=None)
                self.event(c, node, '', 'monitor_incident_opened')
            previous = m['state']
            if pending:
                m['state'] = 'recovering'
            elif m['attempts'] >= MAX_RECOVERIES:
                m['state'] = 'needs_attention'
            elif m['window_count'] >= MAX_RECOVERIES:
                m['state'] = 'rate_limited'
            elif m['last_request'] is not None and now-m['last_request'] < RETRY_DELAY:
                m['state'] = 'cooldown'
            elif self.q(c, "SELECT id FROM jobs WHERE node=? AND state IN ('queued','running')", (node,)).fetchone():
                m['state'] = 'deferred'
            else:
                try:
                    job = self._submit(c, node, 'demo_recover', 'monitor-'+uuid.uuid4().hex)
                except Conflict:
                    m['state'] = 'deferred'
                else:
                    if m['window_count'] == 0:
                        m['window_started'] = now
                    m.update(state='recovering', attempts=m['attempts']+1, job=job,
                             last_request=now, window_count=m['window_count']+1)
                    self.event(c, node, job, 'monitor_recovery_requested')
            if m['state'] in ('needs_attention', 'rate_limited', 'deferred') and m['state'] != previous:
                self.event(c, node, m['job'] or '', 'monitor_'+m['state'])
        if m['state'] != old['state'] and m['state'] in ('suspect', 'verifying'):
            self.event(c, node, m['job'] or '', 'monitor_'+m['state'], str(m['streak']))
        fields = ('enabled','healthy','streak','observed','state','incident_started','attempts',
                  'last_request','job','last_recovery_ms','window_started','window_count')
        self.q(c, 'UPDATE demo_monitor SET '+','.join(k+'=?' for k in fields)+' WHERE node=?',
               tuple(m[k] for k in fields)+(node,))

    def monitor_snapshot(self, c, now):
        result = []
        for raw in self.q(c, 'SELECT * FROM demo_monitor ORDER BY node').fetchall():
            m = dict(raw)
            fresh = bool(m['enabled']) and now-m['observed'] < 5
            result.append({'node':m['node'], 'enabled':bool(m['enabled']), 'fresh':fresh,
                           'healthy':bool(m['healthy']) if fresh else None,
                           'state':m['state'] if fresh else ('unknown' if m['enabled'] else 'disabled'),
                           'incident_started':m['incident_started'], 'attempts':m['attempts'],
                           'last_recovery_ms':m['last_recovery_ms'], 'observed':m['observed']})
        return result
