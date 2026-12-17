"""Prometheus text exposition from the authenticated local snapshot.
No node IDs, job IDs, certificates, or unbounded labels are exposed.
"""
import math


def percentile(samples, q):
    values = sorted(samples)
    return values[max(0, math.ceil(q*len(values))-1)] if values else None


def summarize(snapshot):
    nodes = snapshot['nodes']
    monitor = snapshot.get('monitor', [])
    completed = [j['duration_ms'] for j in snapshot['jobs']
                 if j.get('duration_ms') is not None and j['state'] == 'succeeded'
                 and math.isfinite(j['duration_ms']) and j['duration_ms'] >= 0]
    return {'online':sum(bool(n['online']) for n in nodes), 'enrolled':len(nodes),
            'incidents':sum(m['incident_started'] is not None for m in monitor if m['enabled']),
            'unknown':sum(m['enabled'] and not m['fresh'] for m in monitor),
            'latency_samples':len(completed), 'latency_p95_ms':percentile(completed, .95)}


def exposition(snapshot):
    stats = summarize(snapshot)
    lines = []
    def gauge(name, description, value):
        lines.extend((f'# HELP {name} {description}', f'# TYPE {name} gauge', f'{name} {value}'))
    gauge('fleet_nodes_enrolled', 'Enrolled nodes in the lab database.', stats['enrolled'])
    gauge('fleet_nodes_online', 'Nodes with a fresh heartbeat.', stats['online'])
    gauge('fleet_demo_incidents_open', 'Unresolved incidents in enabled demo monitors.', stats['incidents'])
    gauge('fleet_demo_monitors_unknown', 'Enabled demo monitors without fresh observations.', stats['unknown'])
    gauge('fleet_recent_successful_job_samples', 'Successful jobs with durations among the most recent 50 jobs.', stats['latency_samples'])
    if stats['latency_p95_ms'] is not None:
        gauge('fleet_recent_successful_job_duration_p95_seconds', 'Nearest-rank p95 duration of recent successful jobs; not an SLO.', stats['latency_p95_ms']/1000)
    lines.extend(('# HELP fleet_jobs Jobs currently recorded by state.', '# TYPE fleet_jobs gauge'))
    for state in ('queued','running','succeeded','failed'):
        lines.append(f'fleet_jobs{{state="{state}"}} {int(snapshot["counts"].get(state,0))}')
    return ('\n'.join(lines)+'\n').encode('ascii')
