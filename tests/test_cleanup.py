import unittest
from unittest.mock import patch
from scripts.cleanup import cleanup

class CleanupTests(unittest.TestCase):
    def test_preview_is_read_only(self):
        with patch('scripts.cleanup.subprocess.check_output',side_effect=['','a'*12,'b'*12]), patch('scripts.cleanup.subprocess.run') as run:
            cleanup(['docker'],'fleet-cluster-123456abcdef')
            run.assert_not_called()

    def test_running_project_refused(self):
        with patch('scripts.cleanup.subprocess.check_output',return_value='a'*12), patch('scripts.cleanup.subprocess.run') as run:
            with self.assertRaisesRegex(RuntimeError,'running containers'):
                cleanup(['docker'],'fleet-cluster-123456abcdef',True)
            run.assert_not_called()

    def test_exact_removal(self):
        with patch('scripts.cleanup.subprocess.check_output',side_effect=['','a'*12,'b'*12,'','','']), patch('scripts.cleanup.subprocess.run') as run:
            cleanup(['docker'],'fleet-cluster-123456abcdef',True)
            self.assertEqual([c.args[0] for c in run.call_args_list],[['docker','rm','a'*12],['docker','network','rm','b'*12]])

    def test_other_project_refused(self):
        with patch('scripts.cleanup.subprocess.check_output') as inspect:
            with self.assertRaises(ValueError):cleanup(['docker'],'autogo',True)
            inspect.assert_not_called()
