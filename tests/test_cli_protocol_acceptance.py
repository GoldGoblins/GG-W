"""Small harness safety checks; these do not start any blockchain process."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from backend.test_artifact_budget import ArtifactBudget

PROJECT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('gg_cli_protocol_acceptance',PROJECT/'support/gg-cli/test_protocol_cli.py')
acceptance=importlib.util.module_from_spec(spec);spec.loader.exec_module(acceptance)


class CliProtocolAcceptanceTests(unittest.TestCase):
    def test_live_usage_accepts_windows_regular_files_and_counts_logical_bytes(self):
        with tempfile.TemporaryDirectory(prefix='gg-cli-harness-unit-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                (budget.path/'public.json').write_bytes(b'PUBLIC')
                self.assertEqual(acceptance.usage(budget.path),6)

    def test_private_state_is_isolated_without_mutating_parent_or_copying_tools(self):
        before=dict(os.environ)
        with tempfile.TemporaryDirectory(prefix='gg-cli-harness-unit-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                tools=budget.path/'verified-tools';tools.mkdir()
                scratch=budget.path/'profiles'
                env=acceptance.isolated_environment(scratch,tools)
                self.assertEqual(env['GG_CONSENSUS_TOOLS'],str(tools))
                for name in ('GG_DATA_HOME','XDG_DATA_HOME','XDG_STATE_HOME','XDG_CACHE_HOME',
                        'GG_TERMINAL_STATE_ROOT','GG_TERMINAL_DATA_ROOT','GG_DESKTOP_STATE_ROOT','GG_DESKTOP_DATA_ROOT'):
                    self.assertTrue(Path(env[name]).is_relative_to(scratch),name)
                self.assertEqual(list(tools.iterdir()),[])
        self.assertEqual(dict(os.environ),before)

    def test_capture_drains_public_frames_without_retaining_stdout_dump(self):
        value=dict(schema='gg.terminal.foreground.v1',node_ready=True,certificate_height=4,
            connection_state='CONNECTED',certified_blocks=2,operator_start={'state':'READY'},own_accounts=[dict(profile='CliLightPay',exists=False,
            certificate_height=4,verification_scope='SDK_CERTIFIED_ACCOUNT_MEMBERSHIP_OR_ABSENCE_NOT_FULL_HISTORY_REPLAY')])
        with tempfile.TemporaryDirectory(prefix='gg-cli-harness-unit-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                item=acceptance.Capture([sys.executable,'-X','utf8','-B','-c','import json; print('+repr(json.dumps(value))+')'],
                    cwd=budget.path,env=os.environ.copy())
                item.process.wait(timeout=10);item.finish()
                self.assertTrue(item.metrics()['ready'])
                self.assertTrue(item.metrics()['account_absence_proven'])
                self.assertEqual(item.metrics()['maximum_height'],4)
                self.assertEqual(list(budget.path.iterdir()),[])

    def test_capture_error_exposes_only_bounded_public_code(self):
        with tempfile.TemporaryDirectory(prefix='gg-cli-harness-unit-') as temporary:
            with ArtifactBudget(Path(temporary)) as budget:
                item=acceptance.Capture([sys.executable,'-B','-c',
                    'import json,sys; print(json.dumps({"status":"ERROR","error":"GG_PUBLIC_TEST_FAILURE"})); sys.exit(1)'],
                    cwd=budget.path,env=os.environ.copy())
                item.process.wait(timeout=10)
                with self.assertRaisesRegex(ValueError,'GG_PUBLIC_TEST_FAILURE'):item.finish()
        self.assertEqual(acceptance.public_code(ValueError('private arbitrary error body')),'ValueError')

    def test_node_started_requires_an_actual_current_certificate_and_connection(self):
        value=dict(node_ready=True,certificate_height=4,connection_state='CONNECTED',operator_start={'state':'NODE_STARTED'})
        self.assertTrue(acceptance.certified_ready(value))
        self.assertFalse(acceptance.certified_ready(dict(value,certificate_height=None)))
        self.assertFalse(acceptance.certified_ready(dict(value,connection_state='UNOBSERVED')))
        self.assertFalse(acceptance.certified_ready(dict(value,node_ready=False)))
        self.assertFalse(acceptance.certified_ready(dict(value,operator_start={'state':'WAITING_FOR_CERTIFICATE'})))


if __name__=='__main__':unittest.main()
