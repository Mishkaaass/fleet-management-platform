import unittest
from fleet.trace import Trace


def event(i, job='job-1', ts=None):
    return dict(id=str(i), ts=i if ts is None else ts, node='node-01', job=job, event='queued', detail='inventory')


def snapshot(rows, jobs=(), rollouts=()):
    return dict(audit=rows, jobs=list(jobs), rollouts=list(rollouts), server_time=123)


class TraceTests(unittest.TestCase):
    def test_retains_committed_events_once_in_server_order(self):
        t=Trace()
        t.observe(snapshot([event(1)]))
        t.observe(snapshot([event(3),event(2),event(1)], [{'id':'job-1','state':'running'}]))
        t.observe(snapshot([event(4),event(3)], [{'id':'job-1','state':'succeeded','result':{'os':'linux'}}]))
        result=t.export()
        self.assertEqual([e['id'] for e in result['events']], ['2','3','4'])
        self.assertEqual(result['jobs'][0]['state'],'succeeded')
        self.assertFalse(result['possible_gap'])

    def test_saturated_gap_is_flagged_without_inventing_rows(self):
        t=Trace();t.observe(snapshot([event(1)]));t.observe(snapshot([event(i) for i in range(100,180)]))
        self.assertTrue(t.export()['possible_gap'])
        self.assertEqual(len(t.export()['events']),80)

    def test_baseline_and_unrelated_job_payload_excluded(self):
        t=Trace();t.observe(snapshot([event(1,'old')]))
        t.observe(snapshot([event(1,'old'),event(2,'new')],[{'id':'old'},{'id':'new'}]))
        self.assertEqual(t.export()['jobs'],[{'id':'new'}])
