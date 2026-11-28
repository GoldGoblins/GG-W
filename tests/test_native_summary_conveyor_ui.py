"""Bounded Qt presentation regression; fixtures are not native SDK evidence.

The actual retained graph receives rolling 128-row summaries whose exact public
counter strings exceed 2**53. No node, payment or active application is touched.
"""
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def fixture(directory):
    from PySide6.QtCore import QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtQml import QQmlComponent, QQmlEngine, QQmlExpression, qmlContext
    from PySide6.QtQuick import QQuickWindow

    app = QGuiApplication([])
    engine = QQmlEngine()
    warnings = []
    engine.warnings.connect(lambda rows: warnings.extend(row.toString() for row in rows))
    component = QQmlComponent(engine)
    component.setData(('import QtQuick\nimport ' + json.dumps((ROOT / 'qml/components').as_uri())
                       + '\nBlockRelationsGraph {width:970;height:210;animateChanges:false}').encode(),
                      QUrl.fromLocalFile(str(directory / 'summary-conveyor.qml')))
    assert component.isReady(), [row.toString() for row in component.errors()]
    root = component.create()
    assert root is not None
    window = QQuickWindow()
    window.resize(970, 210)
    root.setParentItem(window.contentItem())
    window.show()

    def js(code):
        expression = QQmlExpression(qmlContext(root), root, code)
        value = expression.evaluate()
        assert not expression.hasError(), expression.error().toString()
        value = value[0] if isinstance(value, tuple) else value
        return value.toVariant() if hasattr(value, 'toVariant') else value

    def identifier(index, source='main'):
        return hashlib.sha256(('public-summary-' + source + '-' + str(index)).encode()).hexdigest()

    first_counter = 9007199254740993
    update_count = 0

    def graph(tip, source='main'):
        rows = []
        for ordinal in range(max(0, tip - 127), tip + 1):
            exact = str(first_counter + ordinal)
            rows.append(dict(hash=identifier(ordinal, source), height=exact, rank=exact,
                layout_rank=len(rows), admission_index=len(rows), canonical_index=exact,
                certificate_height='9223372036854775807', producer_sequence=exact,
                proposer_index=ordinal % 4, transaction_count=1,
                parent_hashes=[identifier(ordinal - 1, source)], state='SDK_CERTIFIED',
                sdk_admission_verified=True, canonical_membership_verified=True,
                payload_authenticated=False, signature_verified=False))
        known = {row['hash'] for row in rows}
        # Real discovery may deliver summaries in a different order. Canonical
        # identity/order must remain exact even above JavaScript's safe range.
        return dict(topology='SDK_CERTIFIED_DAG_SUMMARY_WINDOW',
            source='SYNTHETIC_CERTIFIED_SUMMARY_PRESENTATION_FIXTURE', producer_count=4,
            blocks=list(reversed(rows)), partial_history=True, history_limit=128,
            metrics={'bps':40, 'tps':40},
            edges=[{'from':parent, 'to':row['hash']} for row in rows
                   for parent in row['parent_hashes'] if parent in known])

    def update(packet):
        nonlocal update_count
        update_count += 1
        js('graph=' + json.dumps(packet) + ';refresh()')

    def rows():
        return json.loads(js('JSON.stringify(_allRows)'))

    try:
        update(graph(127))
        app.processEvents()
        assert root.property('shownCount') == root.property('retainedCount') == 128
        assert root.property('edgeCount') == 127
        assert [row['canonical_index'] for row in rows()] == [str(first_counter + i) for i in range(128)]
        assert [row['admission_index'] for row in rows()] == list(range(128))
        retained_hash = identifier(100)
        retained_node = js('nodeItem(' + json.dumps(retained_hash) + ')')
        assert retained_node is not None
        retained_x = retained_node.x()
        geometry = (root.width(), root.height(), root.property('pointPitch'), root.property('displayLimit'))

        root.setProperty('animateChanges', True)
        update(graph(128))
        assert root.property('_flowOffset') > 0, 'The 129th summary must advance the shared conveyor'
        assert root.property('animationRunning')
        assert rows()[-1]['admission_index'] == 128
        root.setProperty('animateChanges', False)
        app.processEvents()
        assert js('nodeItem(' + json.dumps(retained_hash) + ')') is retained_node
        assert abs(retained_node.x() - retained_x) < .001, 'Retained local point geometry must remain stable'

        for tip in range(129, 261):
            update(graph(tip))
        app.processEvents()
        final = rows()
        assert [row['hash'] for row in final] == [identifier(i) for i in range(133, 261)]
        assert [row['canonical_index'] for row in final] == [str(first_counter + i) for i in range(133, 261)]
        assert [row['admission_index'] for row in final] == list(range(133, 261))
        assert root.property('shownCount') == 128 and root.property('edgeCount') == 127
        assert js('graph.blocks[0].admission_index') == 127, 'Incoming evidence must never be rewritten'
        assert js('graph.blocks.every(function(row){return row.payload_authenticated===false && row.signature_verified===false})')
        assert all(not row['signature_verified'] and row['canonical_membership_verified'] for row in final)
        assert geometry == (root.width(), root.height(), root.property('pointPitch'), root.property('displayLimit'))

        # A lower canonical tip must reset despite 127 overlapping hashes.
        update(graph(259))
        assert [row['admission_index'] for row in rows()] == list(range(128))
        assert root.property('_flowOffset') == 0
        # Nonoverlapping source identities also reset local coordinates.
        update(graph(260, 'other'))
        assert [row['admission_index'] for row in rows()] == list(range(128))
        root.setProperty('animateChanges', True)
        update(graph(261, 'other'))
        assert root.property('_flowOffset') > 0
        root.setProperty('animateChanges', False)

        # A display rebase must stay bounded even after a long local run.
        js('_allRows.forEach(function(row){row.admission_index+=5000})')
        update(graph(262, 'other'))
        assert root.property('_coordinateOrigin') >= 5000 and root.property('_coordinateTip') == 127
        assert root.property('shownCount') == 128
        # A failed membership flag still removes the row and its true edge.
        invalid = deepcopy(graph(262, 'other'))
        invalid['blocks'][0]['canonical_membership_verified'] = False
        update(invalid)
        assert root.property('shownCount') == 127 and root.property('edgeCount') == 126
        assert not warnings, warnings
        print(json.dumps(dict(status='PASS', software_only=True, observations=update_count,
            exact_counters_above_2_53=True, rolling_window=128, shared_flow_after_128=True,
            retained_local_geometry=True, backward_and_source_resets=True,
            evidence_flags_preserved=True, node_started=False, warnings=0)))
    finally:
        window.close()
        root.setParentItem(None)
        root.deleteLater()
        window.deleteLater()
        engine.deleteLater()
        app.processEvents()


class NativeSummaryConveyorUiTests(unittest.TestCase):
    def test_exact_native_summary_window_keeps_flowing_after_128(self):
        from backend.test_artifact_budget import ArtifactBudget
        with ArtifactBudget(Path(tempfile.gettempdir())) as budget:
            target = budget.path
            env = dict(os.environ, QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                QT_QUICK_CONTROLS_STYLE='Basic', GG_DESKTOP_STATE_ROOT=str(target / 'state'),
                GG_DESKTOP_DATA_ROOT=str(target / 'data'), QML_DISABLE_DISK_CACHE='1')
            result = subprocess.run([sys.executable, '-X', 'utf8', '-B', str(Path(__file__).resolve()),
                '--fixture', str(target)], cwd=ROOT, env=env, capture_output=True, text=True,
                encoding='utf-8', timeout=25)
            budget.check_budget()
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            print(result.stdout.strip())


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--fixture':
        fixture(Path(sys.argv[2]))
    else:
        unittest.main()
