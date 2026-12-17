"""Bounded observer of committed controller events, not a simulated execution.

Snapshots can arrive after a fast task has completed. Retain the audit rows by
ID, preserving server timestamps. Replay changes only presentation, never jobs.
"""
import copy

MAX_EVENTS = 256


class Trace:
    def __init__(self):
        self.baseline = None
        self.previous = set()
        self.events = {}
        self.jobs = {}
        self.rollouts = {}
        self.gap = False
        self.error = False
        self.observed_at = None

    def observe(self, snapshot):
        rows = snapshot['audit']
        ids = {row['id'] for row in rows}
        self.observed_at = snapshot.get('server_time')
        if self.baseline is None:
            self.baseline = ids
            self.previous = ids
            return
        # A saturated window with no overlap may have lost rows. Never invent
        # stages to fill that gap; alert the reader instead.
        if len(rows) >= 80 and self.previous and not self.previous & ids:
            self.gap = True
        self.previous = ids
        for row in rows:
            if row['id'] not in self.baseline and row['id'] not in self.events:
                if len(self.events) >= MAX_EVENTS:
                    self.gap = True
                    continue
                self.events[row['id']] = copy.deepcopy(row)
        linked = {row['job'] for row in self.events.values() if row['job']}
        for job in snapshot['jobs']:
            if job['id'] in linked:
                self.jobs[job['id']] = copy.deepcopy(job)
        for rollout in snapshot['rollouts']:
            if rollout['id'] in linked:
                self.rollouts[rollout['id']] = copy.deepcopy(rollout)

    def export(self):
        return {'events': sorted(self.events.values(), key=lambda e: (e['ts'], e['id'])),
                'jobs': list(self.jobs.values()), 'rollouts': list(self.rollouts.values()),
                'possible_gap': self.gap, 'capture_error': self.error,
                'observed_at': self.observed_at}
