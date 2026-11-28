"""Doctor checks must stay useful on incomplete installs without side effects."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import patch

from backend import cli_readiness as readiness


class CliReadinessTests(TestCase):
    def test_missing_python_dependency_does_not_import_native_or_start_anything(self):
        with patch.object(readiness, '_dependencies', return_value=['nacl']), \
             patch.object(readiness, '_native', side_effect=AssertionError('native import')):
            value = readiness.check()
        self.assertFalse(value['ready'])
        self.assertFalse(value['dependencies_ready'])
        self.assertEqual(value['checks'][2]['state'], 'NOT_CHECKED')
        self.assertEqual(value['effects'], dict(network_requested=False,node_start=False,profiles_opened=False))

    def test_verified_toolchain_is_prerequisite_evidence_not_execution_or_public_acceptance(self):
        with patch.object(readiness, '_dependencies', return_value=[]), \
             patch.object(readiness, '_native', return_value={'id':'native','state':'VERIFIED'}):
            value = readiness.check()
        self.assertTrue(value['ready'])
        self.assertFalse(value['physical_phone_verified'])
        self.assertFalse(value['public_network_ready'])

    def test_missing_toolchain_has_explicit_install_action_without_installing(self):
        with patch.object(readiness, '_dependencies', return_value=[]), \
             patch.object(readiness, '_native', return_value={'id':'native','state':'MISSING'}):
            value = readiness.check()
        self.assertFalse(value['ready'])
        self.assertIn('--native-only', value['checks'][2]['action'])

    def test_invalid_toolchain_error_cannot_expose_raw_private_path_or_exception(self):
        from backend import gg_consensus as core
        with patch.object(core.BINARY.__class__, 'is_file', return_value=True), \
             patch.object(core, '_validate_binary_at', side_effect=OSError('synthetic private path')):
            value = readiness._native()
        self.assertEqual(value['error'], 'GG_CLI_NATIVE_CHECK_FAILED')
        self.assertNotIn('private path', json.dumps(value))

    def test_explicit_installed_core_location_keeps_receipt_checks_and_requires_absolute_path(self):
        from backend import gg_consensus as core
        selected = str(Path(__file__).resolve().parent/'public-installed-core-fixture')
        with patch.dict(core.os.environ, {'GG_CONSENSUS_TOOLS':selected}):
            self.assertEqual(core._tools_directory(), Path(selected))
        with patch.dict(core.os.environ, {'GG_CONSENSUS_TOOLS':'relative/core'}):
            with self.assertRaisesRegex(ValueError, 'ABSOLUTE_REQUIRED'):
                core._tools_directory()

    def test_native_receipt_for_another_platform_is_rejected_before_node_start(self):
        from backend import gg_consensus as core

        with TemporaryDirectory() as directory:
            tools=Path(directory)
            binary=tools/('gg-consensus-node.exe' if core.os.name=='nt' else 'gg-consensus-node')
            (tools/'build-manifest.json').write_text(json.dumps({
                'binary':binary.name,'goos':'linux','goarch':'amd64',
            }),encoding='utf-8')
            with patch.object(core,'_host_go_target',return_value=('android','arm64')):
                with self.assertRaisesRegex(ValueError,'GG_CONSENSUS_BINARY_WRONG_TARGET'):
                    core._validate_binary_at(tools,binary)


if __name__ == '__main__':
    main()
