"""Fixed unittest harness with a separate, bounded result channel.

The selected local tests still execute Python. This separates their ordinary
output from the runner's result; it is not isolation from malicious test code.
"""
from __future__ import annotations

import json
from pathlib import Path
import re
import sys
import unittest


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 3 or not re.fullmatch(r'tests\.test_[A-Za-z0-9_]+', args[0]):
        raise ValueError('LOCAL_UNITTEST_MODULE_REQUIRED')
    module, destination, run_id = args
    if not re.fullmatch('[a-f0-9]{32}', run_id):
        raise ValueError('TEST_RUN_BINDING_REQUIRED')
    # Running by absolute harness path must retain unittest -m's cwd lookup.
    sys.path.insert(0, str(Path.cwd()))
    suite = unittest.defaultTestLoader.loadTestsFromName(module)
    result = unittest.TextTestRunner(stream=sys.stderr).run(suite)
    report = dict(schema='gg.research-unittest-result.v1', run_id=run_id, module=module,
                  tests_run=result.testsRun, failures=len(result.failures), errors=len(result.errors),
                  skipped=len(result.skipped), expected_failures=len(result.expectedFailures),
                  unexpected_successes=len(result.unexpectedSuccesses))
    # The parent creates a private directory. Do not overwrite a file installed
    # by a test, or follow its symlink to another target.
    with Path(destination).open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=True)
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())
