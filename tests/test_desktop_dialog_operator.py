"""Actual offscreen Qt scenes and production command dispatch, no main state."""
from __future__ import annotations
import ast
import contextlib
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import struct
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

PROJECT = next(p for p in Path(__file__).resolve().parents if (p / 'backend').is_dir())
SOURCE = Path(os.environ.get('DIALOG_SOURCE_ROOT', PROJECT))
sys.path.insert(0, str(PROJECT))
os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
os.environ.setdefault('QT_QUICK_BACKEND', 'software')
os.environ.setdefault('QML_DISABLE_DISK_CACHE', '1')
from PySide6.QtCore import QObject, QTimer, QUrl, Qt, QEvent, QMetaObject
from PySide6.QtGui import QGuiApplication, QWindow
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
from backend.test_artifact_budget import ArtifactBudget
from backend import desktop_operator as original_operator, sensitive_ui_guard

import backend
if SOURCE.resolve() == PROJECT.resolve():
    # Other tests imported in this process must keep the same canonical module.
    operator = original_operator
else:
    spec = importlib.util.spec_from_file_location('backend.desktop_operator', SOURCE / 'backend/desktop_operator.py')
    operator = importlib.util.module_from_spec(spec); spec.loader.exec_module(operator)
    backend.desktop_operator = operator
    sys.modules['backend.desktop_operator'] = operator

tree = ast.parse((SOURCE / 'backend/chat_surface_host.py').read_text(encoding='utf-8'))
host_source = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'ChatSurfaceHost')
definition = ast.parse('class Host(QObject):\n    pass\n').body[0]
definition.body = [n for n in host_source.body if isinstance(n, ast.FunctionDef) and (n.name.startswith('_desk_') or n.name == '_poll_desktop_operator')]
scope = {'QObject': QObject, 'time': time, 'json': json, 'os': os, 'Path': Path, 'Any': object}
exec(compile(ast.fix_missing_locations(ast.Module(body=[definition], type_ignores=[])), '<production dialog operator>', 'exec'), scope)
class Host(scope['Host']):
    """Isolate the presentation recorder outside the extracted desktop methods."""

    def _record_settings_permission_result(self, adapter, operation, native_result):
        # Desktop receipt publication is the subject of these tests. Record
        # the later presentation notification locally, without app state/IO.
        if (adapter != 'desktop' or operation not in operator.ACTIONS
                or type(native_result) is not dict
                or native_result.get('schema') != operator.SCHEMA_RESULT):
            raise AssertionError('INVALID_OWNED_PERMISSION_NOTIFICATION')
        records = self.__dict__.setdefault('_fixture_permission_results', [])
        if len(records) >= 128:
            raise AssertionError('OWNED_PERMISSION_NOTIFICATION_LIMIT')
        records.append((adapter, operation, dict(native_result)))



# Exact011 methods with unchanged shared IO primitives, retained for wire compatibility.
LEGACY011_METHODS = 'def validate_command(value: Any) -> dict[str, Any]:\n    if not isinstance(value, dict):\n        raise DesktopOperatorError("COMMAND_NOT_OBJECT")\n    if value.get("schema") != SCHEMA_COMMAND:\n        raise DesktopOperatorError("COMMAND_SCHEMA_INVALID")\n    action = str(value.get("action") or "")\n    if action not in ACTIONS:\n        raise DesktopOperatorError("ACTION_INVALID")\n    command_id = str(value.get("command_id") or "")\n    if not command_id.startswith("deskop-"):\n        raise DesktopOperatorError("COMMAND_ID_INVALID")\n    name = str(value.get("name") or "")\n    text = value.get("text")\n    if text is None:\n        text = ""\n    if not isinstance(text, str):\n        raise DesktopOperatorError("TEXT_INVALID")\n    visual = bool(value.get("visual", False))\n    if len(text) > 4000:\n        raise DesktopOperatorError("TEXT_TOO_LONG")\n    if len(name) > 120:\n        raise DesktopOperatorError("NAME_TOO_LONG")\n    try:\n        coord_x = int(value.get("x") or 0)\n        coord_y = int(value.get("y") or 0)\n    except (TypeError, ValueError) as exc:\n        raise DesktopOperatorError("COORD_INVALID") from exc\n    button = str(value.get("button") or "left")\n    if button not in BUTTONS:\n        raise DesktopOperatorError("BUTTON_INVALID")\n    if (\n        action in {"CLICK", "HOVER", "MOVE"}\n        and not name\n        and not text\n        and coord_x == 0\n        and coord_y == 0\n    ):\n        raise DesktopOperatorError("TARGET_REQUIRED")\n    if action == "TYPE" and not text:\n        raise DesktopOperatorError("TEXT_REQUIRED")\n    if action == "KEY" and text not in KEYS:\n        raise DesktopOperatorError("KEY_INVALID")\n    if action == "FIND" and not name and not text:\n        raise DesktopOperatorError("FIND_REQUIRED")\n    authorization = _validate_task_scoped_authorization(\n        value.get("task_scoped_authorization")\n    )\n    plan_path = str(value.get(\'plan_path\') or \'\')\n    if action == \'REQUEST_TESTNET_APPROVAL\':\n        # A proposal is data only. It cannot carry, create or replay approval.\n        if (not plan_path or len(plan_path) > 4096 or \'\\x00\' in plan_path\n                or not Path(plan_path).is_absolute() or \'..\' in Path(plan_path).parts\n                or name or text or authorization is not None or visual or coord_x or coord_y):\n            raise DesktopOperatorError(\'TESTNET_PROPOSAL_INVALID\')\n    elif plan_path:\n        raise DesktopOperatorError(\'TESTNET_PROPOSAL_ACTION_REQUIRED\')\n    authority = (\n        _authority_fields({"task_scoped_authorization": authorization})\n        if authorization is not None\n        else _authority_fields({})\n    )\n    return {\n        "schema": SCHEMA_COMMAND,\n        "command_id": command_id,\n        "action": action,\n        "name": name,\n        "text": text,\n        "x": coord_x,\n        "y": coord_y,\n        "button": button,\n        "risk_class": risk_class_for(action),\n        **authority,\n        "visible_cursor": True,\n        "visual": visual,\n        **({\'plan_path\': plan_path} if plan_path else {}),\n    }\n\ndef take_command() -> dict[str, Any] | None:\n    ensure_root()\n    path = ROOT / COMMAND_NAME\n    active = ROOT / ACTIVE_NAME\n    if active.is_file():\n        try:\n            return validate_command(json.loads(active.read_text(encoding="utf-8")))\n        except (OSError, json.JSONDecodeError, DesktopOperatorError):\n            try:\n                active.unlink()\n            except OSError:\n                pass\n            return None\n    if not path.is_file() or path.is_symlink():\n        return None\n    try:\n        raw = path.read_text(encoding="utf-8")\n        command = validate_command(json.loads(raw))\n    except (OSError, json.JSONDecodeError, DesktopOperatorError):\n        try:\n            path.unlink()\n        except OSError:\n            pass\n        return None\n    try:\n        os.replace(path, active)\n    except OSError:\n        return None\n    return command'

def legacy011_operator():
    from types import ModuleType
    legacy=ModuleType('owned_legacy011_operator')
    legacy.__dict__.update(vars(original_operator))
    legacy.__dict__.pop('SCHEMA_WINDOW_COMMAND',None)
    exec(compile(LEGACY011_METHODS,'<frozen011 validator and reader>','exec'),legacy.__dict__)
    return legacy


QML = '''import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs as PackageDialogs
ApplicationWindow {
    id:main; width:500; height:340; visible:true; title:"GG main fixture"
    property real deskX:41; property real deskY:42; property string deskShape:"pointer"
    property bool deskFromChrome:false; property int mainClicks:0
    Button {objectName:"mainButton"; text:"Main only"; x:20;y:20; onClicked:main.mainClicks++}
    TextField {objectName:"mainInput";x:20;y:80;width:160}
    Item {objectName:"deskAgentCursor";width:10;height:10;z:10001;x:main.deskX;y:main.deskY
        Rectangle {anchors.fill:parent;color:"gold"}}
    PackageDialogs.FolderDialog {objectName:"realFolderDialog";title:"Folder fixture"
        options:PackageDialogs.FolderDialog.DontUseNativeDialog;modality:Qt.NonModal}
}
'''
DIALOG = '''import QtQuick
import QtQuick.Controls
Window {
    id:dialog; width:370;height:210;visible:true;title:"Owned fixture";flags:Qt.Dialog
    property int clicks:0; property int presses:0; property int releases:0
    Button {objectName:"dialogButton";text:"Choose folder";x:20;y:20;onClicked:dialog.clicks++}
    TextField {objectName:"dialogInput";x:20;y:80;width:220;focus:true
        Keys.onPressed:function(event){dialog.presses++}
        Keys.onReleased:function(event){dialog.releases++}}
}
'''


class DialogDeskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.resources = contextlib.ExitStack()
        cls.addClassCleanup(cls.resources.close)
        temporary = cls.resources.enter_context(tempfile.TemporaryDirectory(prefix='gg-dialog-scenes012-'))
        cls.budget = cls.resources.enter_context(ArtifactBudget(Path(temporary), byte_cap=16 * 1024**2))
        cls.app = QGuiApplication.instance() or QGuiApplication([])
        cls.app.setApplicationDisplayName('GG AI Desktop')

    @classmethod
    def tearDownClass(cls):
        backend.desktop_operator = original_operator
        sys.modules['backend.desktop_operator'] = original_operator

    def setUp(self):
        self.engine = QQmlApplicationEngine(); self.warnings = []
        self.engine.warnings.connect(lambda rows: self.warnings.extend(r.toString() for r in rows))
        self.engine.loadData(QML.encode(), QUrl('file:///owned-main-fixture.qml'))
        self.main = self.engine.rootObjects()[0]
        self.engine.loadData(DIALOG.encode(), QUrl('file:///owned-dialog-fixture.qml'))
        self.dialog = self.engine.rootObjects()[1]; self.dialog.setTransientParent(self.main)
        self.windows = [self.dialog]; QTest.qWait(35)
        self.host = Host(); h = self.host
        h._qml_root = self.main; h._external_embed = None; h._desk_job = None
        h._desk_dispatching = False; h._desk_observation_seq = 1
        h._desk_timer = QTimer(h); h._desk_timer.setInterval(16)
        h._desk_timer.timeout.connect(h._desk_tick)
        h._gpt_tui_busy = lambda: False
        h._tui_hole = lambda: None
        h.walletCaptureToken = lambda: 0
        h.walletCaptureAllowed = lambda token: token == 0
        h._desk_payment_target = lambda command, previous=None: None
        case_leaf = 'case-' + hashlib.sha256(self.id().encode('utf-8')).hexdigest()[:12]
        self.operator_root = self.budget.path / case_leaf
        self.operator_root.mkdir()
        self.root_patch = patch.object(operator, 'ROOT', self.operator_root); self.root_patch.start()
        self.sensitive_patch = patch.object(sensitive_ui_guard, 'active', return_value=False); self.sensitive_patch.start()

    def tearDown(self):
        self.host._desk_timer.stop()
        if getattr(self.host, '_desk_window_title', ''): self.host._desk_release_dialog()
        for window in self.windows: window.close()
        self.main.close(); self.engine.deleteLater(); QTest.qWait(10)
        self.root_patch.stop(); self.sensitive_patch.stop()
        self.budget.check_budget()

    def command(self, action, *, title='Owned fixture', **fields):
        schema = (operator.SCHEMA_DIALOG_NAVIGATION_COMMAND if action == 'KEY' and fields.get('text') in operator.DIALOG_NAVIGATION_KEYS
                  else operator.SCHEMA_WINDOW_COMMAND if title else operator.SCHEMA_COMMAND)
        return operator.validate_command(dict(schema=schema,
            command_id='deskop-isolated-dialog-fixture', action=action, window_title=title, **fields))

    def run_command(self, action, *, title='Owned fixture', during=None, **fields):
        command = self.command(action, title=title, **fields)
        for name in (operator.ACTIVE_NAME, operator.RESULT_NAME):
            (self.operator_root / name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(command))
        try: self.host._desk_start(command)
        except Exception as error:
            self.host._desk_finish(command, ok=False, **self.host._desk_failure_fields(error, 'COMMAND_START'))
        if during: during()
        for _ in range(350):
            if self.host._desk_job is None: break
            QTest.qWait(16)
        self.assertIsNone(self.host._desk_job, 'bounded command did not finish')
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertNotIn('window_title', result) if not title else self.assertEqual(result['window_title'], title)
        self.assertEqual(self.host._fixture_permission_results[-1], ('desktop', action, result))
        return result

    def extra_dialog(self, *, title='Owned fixture', parent=None, visible=True):
        window = QQuickWindow(); window.setFlags(Qt.Dialog)
        window.setTitle(title); window.resize(300, 200)
        window.setTransientParent(parent); window.setVisible(visible)
        self.windows.append(window); QTest.qWait(10)
        return window

    def test_completed_real_key_receipt_retries_without_repeating_effect(self):
        self.dialog.hide()
        self.main.requestActivate()
        QTest.qWait(20)
        field = self.main.findChild(QObject, 'mainInput')
        field.forceActiveFocus()
        QTest.qWait(10)
        cmd = self.command('KEY', title='', text='Space')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(cmd))
        real = operator._write_exclusive

        def unavailable(path, data):
            if path.name == operator.RESULT_NAME:
                raise OSError('OWNED_RESULT_WRITE_FAILURE')
            return real(path, data)
        with patch.object(operator, '_write_exclusive', side_effect=unavailable):
            self.host._poll_desktop_operator()
            QTest.qWait(20)
            self.host._poll_desktop_operator()
            QTest.qWait(20)
            self.assertEqual(field.property('text'), ' ')
            self.assertIsNotNone(self.host._desk_pending_result)
            self.assertTrue((self.operator_root / operator.ACTIVE_NAME).exists())
        self.host._poll_desktop_operator()
        QTest.qWait(20)
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertEqual(result['reason_code'], 'KEYED')
        self.assertEqual(field.property('text'), ' ')
        self.assertIsNone(self.host._desk_pending_result)
        self.assertFalse((self.operator_root / operator.ACTIVE_NAME).exists())
        next_cmd = dict(cmd, command_id=cmd['command_id'] + '-next')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(next_cmd))
        self.host._poll_desktop_operator()
        QTest.qWait(20)
        self.assertEqual(field.property('text'), '  ')

    def test_fresh_host_marks_old_actual_key_indeterminate_without_replay(self):
        self.dialog.hide()
        self.main.requestActivate()
        QTest.qWait(20)
        field = self.main.findChild(QObject, 'mainInput')
        field.forceActiveFocus()
        QTest.qWait(10)
        cmd = self.command('KEY', title='', text='Space')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(cmd))
        self.assertEqual(operator.take_command(allow_window_target=True, allow_dialog_navigation=True), cmd)
        self.host._desk_send_key('Space')
        QTest.qWait(20)
        fresh = type(self.host)()
        fresh.__dict__.update(self.host.__dict__)
        fresh._desk_job = None
        fresh._desk_dispatching = False
        fresh._desk_pending_result = None
        fresh._poll_desktop_operator()
        QTest.qWait(20)
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertEqual(field.property('text'), ' ')
        self.assertEqual(result['reason_code'], 'DESKTOP_COMMAND_INDETERMINATE')
        self.assertTrue(result['completion_uncertain'])
        self.assertFalse(result['ok'])
        self.assertFalse((self.operator_root / operator.ACTIVE_NAME).exists())

    def test_published_receipt_survives_sync_failure_and_active_cleanup_failure(self):
        self.dialog.hide()
        self.main.requestActivate()
        QTest.qWait(20)
        field = self.main.findChild(QObject, 'mainInput')
        field.forceActiveFocus()
        QTest.qWait(10)
        cmd = self.command('KEY', title='', text='Space')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(cmd))
        with patch.object(operator, 'sync_directory', side_effect=OSError('OWNED_SYNC_FAILURE')):
            self.host._poll_desktop_operator()
            QTest.qWait(20)
            published = (self.operator_root / operator.RESULT_NAME).read_bytes()
            self.host._poll_desktop_operator()
            QTest.qWait(20)
            self.assertEqual((self.operator_root / operator.RESULT_NAME).read_bytes(), published)
            self.assertEqual(field.property('text'), ' ')
        real = Path.unlink

        def retained(path, *args, **kwargs):
            if path == self.operator_root / operator.ACTIVE_NAME:
                raise OSError('OWNED_ACTIVE_CLEANUP_FAILURE')
            return real(path, *args, **kwargs)
        with patch.object(Path, 'unlink', retained):
            self.host._poll_desktop_operator()
            QTest.qWait(20)
            self.assertTrue((self.operator_root / operator.ACTIVE_NAME).exists())
            fresh = type(self.host)()
            fresh.__dict__.update(self.host.__dict__)
            fresh._desk_pending_result = None
            fresh._poll_desktop_operator()
            QTest.qWait(20)
            self.assertEqual(field.property('text'), ' ')
            self.assertEqual((self.operator_root / operator.RESULT_NAME).read_bytes(), published)
        self.host._poll_desktop_operator()
        QTest.qWait(20)
        self.assertFalse((self.operator_root / operator.ACTIVE_NAME).exists())
        self.assertEqual(field.property('text'), ' ')

    def test_pending_completed_receipt_cannot_remove_foreign_claim(self):
        cmd = self.command('KEY', title='', text='Space')
        other = dict(cmd, command_id=cmd['command_id'] + '-foreign')
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(other))
        self.host._desk_pending_result = (cmd, operator.make_result(cmd, ok=True, reason_code='KEYED'))
        self.host._poll_desktop_operator()
        self.assertIsNone(self.host._desk_pending_result)
        self.assertEqual(json.loads((self.operator_root / operator.ACTIVE_NAME).read_text(encoding='utf-8')), other)
        self.assertFalse((self.operator_root / operator.RESULT_NAME).exists())

    def test_completed_legacy_receipt_precedes_capability_rejection(self):
        cases = (('Enter', {}, 'DESKTOP_WINDOW_TARGET_UNSUPPORTED'), ('Ctrl+L', dict(allow_window_target=True), 'DESKTOP_DIALOG_NAVIGATION_UNSUPPORTED'))
        for key, capabilities, reason in cases:
            with self.subTest(key=key):
                cmd = self.command('KEY', text=key)
                cmd['command_id'] += '-completed-' + key.replace('+', '')
                done = operator.make_result(cmd, ok=True, reason_code='KEYED')
                done.pop('command_fingerprint', None)
                (self.operator_root / operator.RESULT_NAME).unlink(missing_ok=True)
                operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(cmd))
                operator._write_exclusive(self.operator_root / operator.RESULT_NAME, operator._canonical(done))
                receipt = (self.operator_root / operator.RESULT_NAME).read_bytes()
                self.assertIsNone(operator.take_command(**capabilities))
                self.assertEqual((self.operator_root / operator.RESULT_NAME).read_bytes(), receipt)
                self.assertFalse((self.operator_root / operator.ACTIVE_NAME).exists())
                pending = dict(cmd, command_id=cmd['command_id'] + '-unfinished')
                operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(pending))
                self.assertIsNone(operator.take_command(**capabilities))
                result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
                self.assertEqual(result['command_id'], pending['command_id'])
                self.assertEqual(result['reason_code'], reason)
                self.assertFalse(result['ok'])
                self.assertEqual(self.dialog.property('presses'), 0)
                self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_new_same_id_changed_key_is_indeterminate_without_input(self):
        original = self.command('KEY', title='', text='Space')
        changed = dict(original, text='Enter')
        prior = operator.make_result(original, ok=True, reason_code='KEYED')
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(changed))
        operator._write_exclusive(self.operator_root / operator.RESULT_NAME, operator._canonical(prior))
        self.host._poll_desktop_operator()
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
        self.assertEqual(result['reason_code'], 'DESKTOP_COMMAND_INDETERMINATE')
        self.assertTrue(result['completion_uncertain'])
        self.assertFalse(result['ok'])
        self.assertTrue(operator._result_fingerprint_matches(result, changed))
        self.assertFalse(operator._result_fingerprint_matches(result, original))
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')
        self.assertEqual(self.dialog.property('presses'), 0)

    def test_completed_receipt_cleanup_preserves_same_id_different_target(self):
        original = self.command('KEY', title='', text='Space')
        changed = dict(original, text='Enter')
        done = operator.make_result(original, ok=True, reason_code='KEYED')
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(changed))
        operator.write_result(done)
        active = json.loads((self.operator_root / operator.ACTIVE_NAME).read_text(encoding='utf-8'))
        self.assertEqual(active, changed)
        self.host._desk_pending_result = (original, done)
        self.host._poll_desktop_operator()
        self.assertEqual(json.loads((self.operator_root / operator.ACTIVE_NAME).read_text(encoding='utf-8')), changed)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_submit_ignores_same_id_result_for_other_validated_command(self):
        original = self.command('KEY', title='', text='Space')
        changed = dict(original, text='Enter')
        old = operator.make_result(original, ok=True, reason_code='KEYED')
        new = operator.make_result(changed, ok=False, reason_code='DESKTOP_COMMAND_INDETERMINATE')
        real = operator._write_exclusive
        sleeps = []

        def publish(path, data):
            real(path, data)
            if path.name == operator.COMMAND_NAME:
                operator.write_result(old)

        def complete(_seconds):
            sleeps.append(True)
            operator.write_result(new)
        with patch.object(operator, '_write_exclusive', side_effect=publish), patch.object(operator.time, 'sleep', side_effect=complete):
            result = operator.submit(changed, timeout=1)
        self.assertEqual(result['reason_code'], 'DESKTOP_COMMAND_INDETERMINATE')
        self.assertEqual(sleeps, [True])
        self.assertNotIn('command_fingerprint', result)
        self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')

    def test_schema_and_cli_are_optional_exact_and_effect_neutral(self):
        for title in (None, 17, 'x' * 256, 'x\n', 'x\x9b', 'x\u202e', 'x\u2066', 'x\U000e0001'):
            with self.subTest(title_type=type(title).__name__), self.assertRaisesRegex(operator.DesktopOperatorError, 'WINDOW_TITLE_INVALID'):
                self.command('SNAPSHOT', title=title)
        for action in ('SNAPSHOT', 'FIND', 'MOVE', 'HOVER', 'CLICK', 'TYPE', 'KEY'):
            fields = {'text': 'Enter'} if action == 'KEY' else {'text': 'a'} if action in ('FIND', 'TYPE') else {'x': 1}
            result = self.command(action, **fields)
            self.assertEqual(result['action_authority'], 'NONE')
            self.assertEqual(result['risk_class'], operator.risk_class_for(action))
        for action, fields in [('snapshot', {}), ('find', {'query': 'dialogInput'}), ('key', {'key': 'Enter'})]:
            args = [action] + ([fields['query']] if action == 'find' else [fields['key']] if action == 'key' else [])
            with patch.object(operator, 'submit', return_value={'ok': True}) as submit, \
                    patch.object(operator.task_scoped_action_grant, 'runtime_authorize_effect', return_value=None), \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(operator.main(['--window-title', 'Owned fixture'] + args), 0)
            self.assertEqual(submit.call_args.args[0]['window_title'], 'Owned fixture')
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(operator.main(['--window-title', 'Owned fixture', 'batch']), 1)

    def test_semantic_snapshot_and_find_stay_inside_dialog(self):
        result = self.run_command('SNAPSHOT')
        self.assertTrue(result['ok']); self.assertEqual(result['reason_code'], 'OBSERVED')
        self.assertTrue(any('dialogInput' in row for row in result['names']))
        self.assertFalse(any('mainInput' in row or 'Main only' in row for row in result['names']))
        self.assertEqual(self.run_command('FIND', text='dialogButton')['reason_code'], 'FOUND')
        self.assertEqual(self.run_command('FIND', text='mainButton')['reason_code'], 'NO_MATCH')
        self.assertIs(self.host._desk_window(), self.main)

    def test_visual_snapshot_captures_selected_scene_dimensions(self):
        result=self.run_command('SNAPSHOT', visual=True)
        self.assertEqual(result['reason_code'], 'SNAPSHOT')
        image=Path(result['image'])
        self.assertEqual(image.parent, self.operator_root)
        header=image.read_bytes()[:24]
        self.assertEqual(header[:8], b'\x89PNG\r\n\x1a\n')
        self.assertEqual(struct.unpack('>II', header[16:24]), (370, 210))

    def test_foreign_scene_loader_property_cannot_inject_a_target(self):
        self.dialog.findChild(QQuickItem, 'dialogInput').setProperty('item', self.main.findChild(QQuickItem, 'mainInput'))
        result=self.run_command('FIND', text='mainInput')
        self.assertEqual(result['reason_code'], 'NO_MATCH')

    def test_actual_nonmodal_qtquick_folder_dialog_is_selectable(self):
        folder=self.main.findChild(QObject, 'realFolderDialog')
        self.assertIsNotNone(folder)
        folder.setProperty('currentFolder', QUrl.fromLocalFile(str(self.operator_root)))
        QMetaObject.invokeMethod(folder, 'open'); QTest.qWait(80)
        try:
            window=self.host._desk_dialog_window('Folder fixture')
            self.assertIsInstance(window, QQuickWindow)
            self.assertIs(window.transientParent(), self.main)
            self.assertEqual(window.modality(), Qt.NonModal)
            self.assertEqual(self.run_command('SNAPSHOT', title='Folder fixture')['reason_code'], 'OBSERVED')
            result=self.run_command('SNAPSHOT', title='Folder fixture', visual=True)
            self.assertEqual(result['reason_code'], 'SNAPSHOT')
            header=Path(result['image']).read_bytes()[:24]
            self.assertEqual(struct.unpack('>II', header[16:24]), (window.width(), window.height()))
        finally:
            QMetaObject.invokeMethod(folder, 'close'); QTest.qWait(15)

    def test_default_stays_main_and_suffix_is_exact(self):
        self.assertIs(self.host._desk_window(), self.main)
        self.assertEqual(self.run_command('FIND', title='', text='mainButton')['reason_code'], 'FOUND')
        self.assertEqual(self.run_command('FIND', title='Owned fixture - GG AI Desktop', text='dialogButton')['reason_code'], 'FOUND')
        for title in ('Owned', 'owned fixture', 'Owned fixture - wrong app'):
            self.assertEqual(self.run_command('SNAPSHOT', title=title)['reason_code'], 'DESKTOP_WINDOW_UNAVAILABLE')

    def test_unique_owned_visible_and_qquick_only(self):
        foreign = self.extra_dialog()
        # An unowned lookalike cannot replace an owned scene.
        self.assertIs(self.host._desk_dialog_window('Owned fixture'), self.dialog)
        self.dialog.hide()
        self.assertEqual(self.run_command('SNAPSHOT')['reason_code'], 'DESKTOP_WINDOW_UNAVAILABLE')
        self.dialog.show(); foreign.setTransientParent(self.main)
        self.assertEqual(self.run_command('SNAPSHOT')['reason_code'], 'DESKTOP_WINDOW_AMBIGUOUS')
        foreign.hide(); self.assertIs(self.host._desk_dialog_window('Owned fixture'), self.dialog)
        self.dialog.hide()
        native = QWindow(); native.setFlags(Qt.Dialog); native.setTitle('Owned fixture')
        native.setTransientParent(self.main); native.show(); self.windows.append(native)
        self.assertEqual(self.run_command('SNAPSHOT')['reason_code'], 'DESKTOP_WINDOW_UNSUPPORTED')

    def test_root_binding_remains_authoritative(self):
        self.host._desk_binding_category = lambda: 'ROOT_DELETED'
        result = self.run_command('SNAPSHOT')
        self.assertEqual(result['reason_code'], 'DESKTOP_BINDING_INVALID')
        self.assertEqual(result['names'], [])

    def test_old_host_reader_rejects_selector_before_dispatch_or_replay(self):
        for filename in (operator.COMMAND_NAME, operator.ACTIVE_NAME):
            with self.subTest(filename=filename):
                command=self.command('CLICK', name='dialogButton')
                operator._write_exclusive(self.operator_root / filename, operator._canonical(command))
                self.assertIsNone(operator.take_command())
                result=json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))
                self.assertEqual(result['reason_code'], 'DESKTOP_WINDOW_TARGET_UNSUPPORTED')
                self.assertEqual(result['action_authority'], 'NONE')
                self.assertFalse((self.operator_root / filename).exists())
                self.assertIsNone(operator.take_command())
                (self.operator_root / operator.RESULT_NAME).unlink()
        command=self.command('CLICK', name='dialogButton')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(command))
        self.assertEqual(operator.take_command(allow_window_target=True), command)
        (self.operator_root / operator.ACTIVE_NAME).unlink()
        command=self.command('SNAPSHOT', title='')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(command))
        self.assertEqual(operator.take_command(), command)
        self.assertEqual(self.dialog.property('clicks'), 0)

    def test_actual_cached_original011_validator_and_take_reject_v2(self):
        legacy=legacy011_operator()
        command=self.command('CLICK', name='dialogButton')
        self.assertEqual(command['schema'], 'gg.desktop-operator-command.v2')
        # These are the exact frozen011 validator/reader methods, with the
        # unchanged shared IO primitives; not a mock of v2 validation.
        self.assertFalse(hasattr(legacy, 'SCHEMA_WINDOW_COMMAND'))
        with self.assertRaisesRegex(legacy.DesktopOperatorError, 'COMMAND_SCHEMA_INVALID'):
            legacy.validate_command(command)
        old_v1=dict(command, schema=legacy.SCHEMA_COMMAND)
        self.assertNotIn('window_title', legacy.validate_command(old_v1))
        with self.assertRaisesRegex(operator.DesktopOperatorError, 'WINDOW_SELECTOR_SCHEMA_REQUIRED'):
            operator.validate_command(old_v1)
        with patch.object(legacy, 'ROOT', self.operator_root):
            for filename in (operator.COMMAND_NAME, operator.ACTIVE_NAME):
                legacy._write_exclusive(self.operator_root / filename, legacy._canonical(command))
                self.assertIsNone(legacy.take_command())
                self.assertFalse((self.operator_root / filename).exists())
                self.assertFalse((self.operator_root / operator.ACTIVE_NAME).exists())
        default=self.command('SNAPSHOT', title='')
        self.assertEqual(default['schema'], legacy.SCHEMA_COMMAND)
        self.assertEqual(legacy.validate_command(default), default)
        self.assertEqual(self.dialog.property('clicks'), 0)

    def test_actual_click_type_key_release_hover_move_and_cursor_restore(self):
        cursor = self.main.findChild(QQuickItem, 'deskAgentCursor')
        previous_parent = cursor.parentItem(); observations = []
        def sample():
            self.assertIs(cursor.parentItem(), self.dialog.contentItem())
            start = (cursor.x(), cursor.y()); QTest.qWait(100)
            observations.append((start, (cursor.x(), cursor.y())))
            self.assertTrue(cursor.isVisible())
        clicked = self.run_command('CLICK', name='dialogButton', during=sample)
        self.assertEqual(clicked['reason_code'], 'CLICKED'); self.assertEqual(self.dialog.property('clicks'), 1)
        self.assertEqual(self.main.property('mainClicks'), 0)
        self.assertNotEqual(observations[0][0], observations[0][1], 'no visible pointer movement')
        self.assertIs(cursor.parentItem(), previous_parent)
        self.assertEqual((self.main.property('deskX'), self.main.property('deskY')), (41, 42))
        typed = self.run_command('TYPE', name='dialogInput', text='Åä 12')
        self.assertEqual(typed['reason_code'], 'TYPED')
        field = self.dialog.findChild(QQuickItem, 'dialogInput')
        self.assertEqual(field.property('text'), 'Åä 12')
        self.assertEqual(self.run_command('KEY', text='Backspace')['reason_code'], 'KEYED')
        self.assertEqual(field.property('text'), 'Åä 1')
        self.assertEqual(self.dialog.property('presses'), self.dialog.property('releases'))
        self.assertEqual(self.run_command('HOVER', name='dialogButton')['reason_code'], 'HOVERED')
        self.assertEqual(self.run_command('MOVE', x=65, y=70)['reason_code'], 'MOVED')

    def test_drift_hidden_reowned_and_duplicate_rejected_before_effect(self):
        cursor = self.main.findChild(QQuickItem, 'deskAgentCursor'); parent = cursor.parentItem()
        for mutate in (lambda: self.dialog.hide(), lambda: self.dialog.setTransientParent(None),
                       lambda: self.extra_dialog(parent=self.main)):
            self.dialog.show(); self.dialog.setTransientParent(self.main)
            result = self.run_command('CLICK', name='dialogButton', during=mutate)
            self.assertIn(result['reason_code'], ('DESKTOP_WINDOW_UNAVAILABLE', 'DESKTOP_WINDOW_AMBIGUOUS'))
            self.assertEqual(self.dialog.property('clicks'), 0)
            self.assertIs(cursor.parentItem(), parent)
            for window in self.windows[1:]: window.hide()

    def test_same_title_replacement_cannot_adopt_new_window(self):
        def swap():
            self.dialog.hide()
            self.extra_dialog(parent=self.main)
        result=self.run_command('CLICK', name='dialogButton', during=swap)
        self.assertEqual(result['reason_code'], 'DESKTOP_WINDOW_CHANGED')
        self.assertEqual(self.dialog.property('clicks'), 0)

    def test_type_focus_drift_stops_remaining_characters(self):
        field=self.dialog.findChild(QQuickItem, 'dialogInput')
        other=self.dialog.findChild(QQuickItem, 'dialogButton')
        timer=QTimer(); timer.setInterval(5)
        def drift():
            if self.host._desk_job and self.host._desk_job.get('typing') and field.property('text'):
                other.forceActiveFocus(); timer.stop()
        timer.timeout.connect(drift)
        try:
            timer.start()
            result=self.run_command('TYPE', name='dialogInput', text='abcdef')
        finally: timer.stop()
        self.assertEqual(result['reason_code'], 'DESKTOP_DIALOG_TARGET_INVALID')
        self.assertGreater(len(field.property('text')), 0)
        self.assertLess(len(field.property('text')), 6)

    def test_native_tui_priority_preserved_only_for_default_main(self):
        class Native:
            def __init__(self): self.calls=[]
            def key(self, key): self.calls.append(('key', key)); return True
            def click(self, *args): self.calls.append(('click', args)); return True
            def char(self, ch): self.calls.append(('char', ch)); return True
            def move_pointer(self, *args): self.calls.append(('move', args)); return True
        native=Native(); self.host._external_embed=native
        self.host._desk_send_key('Space'); self.host._desk_send_click(1, 1, 'left')
        self.host._desk_send_char('a'); self.host._desk_send_move(1, 1)
        self.assertEqual(len(native.calls), 4)
        native.calls.clear()
        self.assertEqual(self.run_command('TYPE', name='dialogInput', text='x')['reason_code'], 'TYPED')
        self.assertEqual(self.run_command('KEY', text='Space')['reason_code'], 'KEYED')
        self.assertEqual(self.run_command('HOVER', name='dialogButton')['reason_code'], 'HOVERED')
        self.assertEqual(native.calls, [])

    def test_busy_and_sensitive_guards_no_dialog_effects(self):
        self.host._gpt_tui_busy = lambda: True
        result = self.run_command('CLICK', name='dialogButton')
        self.assertEqual(result['reason_code'], 'BUSY'); self.assertEqual(self.dialog.property('clicks'), 0)
        self.host._gpt_tui_busy = lambda: False
        self.host.walletCaptureToken = lambda: -1
        result = self.run_command('SNAPSHOT')
        self.assertEqual(result['reason_code'], 'SENSITIVE_UI_ACTIVE'); self.assertEqual(result['names'], [])

    def test_sensitive_guard_drift_stops_key_coordinate_click_and_remaining_type(self):
        cursor=self.main.findChild(QQuickItem, 'deskAgentCursor'); parent=cursor.parentItem()
        for action, fields in [('KEY', {'text':'Space'}), ('CLICK', {'x':40, 'y':40})]:
            self.host.walletCaptureToken=lambda:0
            before=(self.dialog.property('clicks'), self.dialog.property('presses'))
            result=self.run_command(action, during=lambda:setattr(self.host, 'walletCaptureToken', lambda:-1), **fields)
            self.assertEqual(result['reason_code'], 'SENSITIVE_UI_ACTIVE')
            self.assertEqual((self.dialog.property('clicks'), self.dialog.property('presses')), before)
            self.assertIs(cursor.parentItem(), parent)
        self.host.walletCaptureToken=lambda:0
        field=self.dialog.findChild(QQuickItem, 'dialogInput')
        timer=QTimer();timer.setInterval(5)
        def drift():
            if self.host._desk_job and self.host._desk_job.get('typing') and field.property('text'):
                self.host.walletCaptureToken=lambda:-1;timer.stop()
        timer.timeout.connect(drift)
        try:
            timer.start();result=self.run_command('TYPE',name='dialogInput',text='abcdef')
        finally: timer.stop()
        self.assertEqual(result['reason_code'], 'SENSITIVE_UI_ACTIVE')
        self.assertGreater(len(field.property('text')),0)
        self.assertLess(len(field.property('text')),6)
        self.assertIs(cursor.parentItem(),parent)

    def test_coordinates_outside_dialog_are_rejected_and_restored(self):
        cursor = self.main.findChild(QQuickItem, 'deskAgentCursor'); parent=cursor.parentItem()
        result = self.run_command('CLICK', x=900, y=100)
        self.assertEqual(result['reason_code'], 'DESKTOP_DIALOG_TARGET_INVALID')
        self.assertEqual(self.dialog.property('clicks'), 0)
        self.assertIs(cursor.parentItem(), parent)

    def test_dialog_navigation_v3_requires_exact_title_key_and_schema(self):
        for key in ('Ctrl+L','Ctrl+A'):
            command=self.command('KEY',text=key)
            self.assertEqual(command['schema'],operator.SCHEMA_DIALOG_NAVIGATION_COMMAND)
            self.assertEqual(command['action_authority'],'NONE')
            self.assertEqual(command['risk_class'],'YELLOW')
            for changed in (dict(command,schema=operator.SCHEMA_WINDOW_COMMAND),
                            dict(command,schema=operator.SCHEMA_COMMAND,window_title=''),
                            dict(command,window_title=''),dict(command,text='Enter'),dict(command,action='TYPE')):
                with self.assertRaises(operator.DesktopOperatorError):operator.validate_command(changed)
            with patch.object(operator,'submit',return_value={'ok':True}) as submit, \
                 patch.object(operator.task_scoped_action_grant,'runtime_authorize_effect',return_value=None), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(operator.main(['--window-title','Owned fixture','key',key]),0)
            self.assertEqual(submit.call_args.args[0]['schema'],operator.SCHEMA_DIALOG_NAVIGATION_COMMAND)
        self.assertEqual(self.command('KEY',title='',text='Enter')['schema'],operator.SCHEMA_COMMAND)
        self.assertEqual(self.command('KEY',text='Enter')['schema'],operator.SCHEMA_WINDOW_COMMAND)
        with patch.object(operator,'submit',return_value={'ok':True}) as submit, \
             patch.object(operator.task_scoped_action_grant,'runtime_authorize_effect',return_value=None), \
             contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(operator.main(['--window-title','Owned fixture','type','owned path','--x','123','--y','42']),0)
        typed=submit.call_args.args[0]
        self.assertEqual((typed['schema'],typed['x'],typed['y']),('gg.desktop-operator-command.v2',123,42))
        self.host._external_embed=SimpleNamespace(key=lambda _:self.fail('DEFAULT_MAIN_EMBED_INPUT'))
        try:
            for key in ('Ctrl+L','Ctrl+A'):
                with self.assertRaisesRegex(RuntimeError,'DESKTOP_DIALOG_NAVIGATION_REQUIRED'):
                    self.host._desk_send_key(key)
        finally:self.host._external_embed=None

    def test_loaded013_reader_default_rejects_new_dialog_navigation_before_replay(self):
        for key in ('Ctrl+L','Ctrl+A'):
            for filename in (operator.COMMAND_NAME,operator.ACTIVE_NAME):
                command=self.command('KEY',text=key)
                operator._write_exclusive(self.operator_root/filename,operator._canonical(command))
                self.assertIsNone(operator.take_command(allow_window_target=True))
                result=json.loads((self.operator_root/operator.RESULT_NAME).read_text(encoding='utf-8'))
                self.assertEqual(result['reason_code'],'DESKTOP_DIALOG_NAVIGATION_UNSUPPORTED')
                self.assertFalse((self.operator_root/filename).exists())
                self.assertIsNone(operator.take_command(allow_window_target=True))
                (self.operator_root/operator.RESULT_NAME).unlink()
        command=self.command('KEY',text='Ctrl+L')
        operator._write_exclusive(self.operator_root/operator.COMMAND_NAME,operator._canonical(command))
        self.assertEqual(operator.take_command(allow_window_target=True,allow_dialog_navigation=True),command)
        (self.operator_root/operator.ACTIVE_NAME).unlink()
        self.assertEqual(self.dialog.property('presses'),0)
        self.assertEqual(self.dialog.property('releases'),0)

    def test_frozen013_parser_and_reader_reject_v3_pending_and_active(self):
        from types import ModuleType
        legacy=ModuleType('frozen013');legacy.__dict__.update(operator.__dict__)
        legacy.__dict__.pop('SCHEMA_DIALOG_NAVIGATION_COMMAND',None)
        exec(LEGACY013_METHODS,legacy.__dict__)
        command=self.command('KEY',text='Ctrl+L')
        with self.assertRaisesRegex(legacy.DesktopOperatorError,'COMMAND_SCHEMA_INVALID'):
            legacy.validate_command(command)
        with patch.object(legacy,'ROOT',self.operator_root):
            for filename in (operator.COMMAND_NAME,operator.ACTIVE_NAME):
                operator._write_exclusive(self.operator_root/filename,operator._canonical(command))
                self.assertIsNone(legacy.take_command(allow_window_target=True))
                self.assertFalse((self.operator_root/filename).exists())
        self.assertEqual(self.dialog.property('presses'),0)

    def test_dialog_progress_marks_dispatch_and_restore_without_payload(self):
        path = self.operator_root / 'dialog-progress.json'
        original = self.host._desk_send_key
        observed = []
        def dispatch(key):
            record = json.loads(path.read_text(encoding='utf-8'))
            observed.append(record['phase'])
            self.assertEqual(set(record), {'schema', 'process', 'recorded_ns', 'phase'})
            self.assertEqual(record['schema'], 'gg.desktop-dialog-progress.v1')
            self.assertEqual(record['process'], os.getpid())
            self.assertIs(type(record['recorded_ns']), int)
            self.assertLess(path.stat().st_size, 512)
            return original(key)
        with patch.object(self.host, '_desk_send_key', side_effect=dispatch):
            result = self.run_command('KEY', text='Ctrl+A')
        self.assertTrue(result['ok'])
        self.assertEqual(observed, ['KEY_DISPATCH_BEGIN'])
        self.assertEqual(json.loads(path.read_text(encoding='utf-8'))['phase'], 'CURSOR_RESTORED')
        self.assertIs(self.host._desk_window(), self.main)
        self.assertEqual(self.main.property('mainClicks'), 0)

    def test_dialog_progress_write_error_does_not_change_key_or_result(self):
        original = operator._write_exclusive
        def write(path, data):
            if path.name == 'dialog-progress.json':
                raise OSError('OWNED_DIAGNOSTIC_WRITE_FAILURE')
            return original(path, data)
        with patch.object(operator, '_write_exclusive', side_effect=write):
            result = self.run_command('KEY', text='Ctrl+A')
        self.assertTrue(result['ok'])
        self.assertEqual(result['reason_code'], 'KEYED')
        self.assertEqual(self.dialog.property('presses'), 1)
        self.assertEqual(self.dialog.property('releases'), 1)
        self.assertFalse((self.operator_root / 'dialog-progress.json').exists())
        self.assertIs(self.host._desk_window(), self.main)

    def test_folder_location_shortcut_preserves_modifiers_without_queued_work(self):
        from PySide6.QtCore import QCoreApplication
        from PySide6.QtGui import QGuiApplication, QKeySequence, QShortcut
        folder = self.main.findChild(QObject, 'realFolderDialog')
        folder.setProperty('currentFolder', QUrl.fromLocalFile(str(self.operator_root)))
        prior = QGuiApplication.keyboardModifiers()
        activated = []
        unknown = QShortcut(QKeySequence(Qt.Key.Key_unknown), self.main)
        unknown.activated.connect(lambda: activated.append('unexpected'))
        modifiers = (Qt.NoModifier, Qt.ShiftModifier, Qt.AltModifier, Qt.ControlModifier, Qt.MetaModifier, Qt.ShiftModifier | Qt.AltModifier)
        try:
            for saved in modifiers:
                with self.subTest(modifiers=saved.value):
                    QMetaObject.invokeMethod(folder, 'open')
                    QTest.qWait(50)
                    window = self.host._desk_dialog_window('Folder fixture')
                    command = self.command('KEY', title='Folder fixture', text='Ctrl+L')
                    self.host._desk_bind_dialog(command)
                    QTest.keyEvent(QTest.KeyAction.Shortcut, window, Qt.Key.Key_unknown, saved)
                    self.assertEqual(QGuiApplication.keyboardModifiers(), saved)
                    queued = []
                    QTimer.singleShot(0, lambda: queued.append('pending'))
                    try:
                        self.host._desk_send_key('Ctrl+L')
                        field = window.activeFocusItem()
                        self.assertIsNotNone(field)
                        self.assertTrue(field.isVisible())
                        self.assertTrue(field.property('text'))
                        self.assertEqual(field.property('selectedText'), field.property('text'))
                        self.assertEqual(queued, [], 'Ctrl+L re-entered unrelated GUI work')
                        self.assertEqual(QGuiApplication.keyboardModifiers(), saved)
                        self.assertEqual(activated, [])
                    finally:
                        self.host._desk_release_dialog()
                    QCoreApplication.processEvents()
                    self.assertEqual(queued, ['pending'])
                    self.assertEqual(self.main.property('mainClicks'), 0)
                    self.assertEqual(self.dialog.property('presses'), 0)
                    self.assertEqual(self.main.findChild(QObject, 'mainInput').property('text'), '')
                    QMetaObject.invokeMethod(folder, 'close')
                    QTest.qWait(5)
        finally:
            if getattr(self.host, '_desk_window_title', ''):
                self.host._desk_release_dialog()
            QTest.keyEvent(QTest.KeyAction.Shortcut, self.main, Qt.Key.Key_unknown, prior)
            QMetaObject.invokeMethod(folder, 'close')
            QTest.qWait(10)

    def test_folder_location_shortcut_restores_modifiers_when_dispatch_raises(self):
        from PySide6.QtGui import QGuiApplication
        folder = self.main.findChild(QObject, 'realFolderDialog')
        folder.setProperty('currentFolder', QUrl.fromLocalFile(str(self.operator_root)))
        QMetaObject.invokeMethod(folder, 'open')
        QTest.qWait(50)
        prior = QGuiApplication.keyboardModifiers()
        real = QTest.keyEvent
        try:
            window = self.host._desk_dialog_window('Folder fixture')
            self.host._desk_bind_dialog(self.command('KEY', title='Folder fixture', text='Ctrl+L'))
            real(QTest.KeyAction.Shortcut, window, Qt.Key.Key_unknown, Qt.ShiftModifier)
            calls = []

            def raises(action, target, key, modifiers):
                calls.append((target, key, modifiers))
                real(action, target, key, modifiers)
                if key == Qt.Key.Key_L:
                    raise RuntimeError('OWNED_DISPATCH_FAILURE')
            with patch.object(QTest, 'keyEvent', side_effect=raises):
                with self.assertRaisesRegex(RuntimeError, 'OWNED_DISPATCH_FAILURE'):
                    self.host._desk_send_key('Ctrl+L')
            self.assertEqual(QGuiApplication.keyboardModifiers(), Qt.ShiftModifier)
            self.assertEqual(len(calls), 2)
            self.assertIs(calls[1][0], window)
            self.assertEqual(calls[1][1], Qt.Key.Key_unknown)
        finally:
            if getattr(self.host, '_desk_window_title', ''):
                self.host._desk_release_dialog()
            real(QTest.KeyAction.Shortcut, self.main, Qt.Key.Key_unknown, prior)
            QMetaObject.invokeMethod(folder, 'close')
            QTest.qWait(10)

    def test_folder_location_shortcut_restores_original_main_after_dialog_destruction(self):
        from PySide6.QtGui import QGuiApplication
        from shiboken6 import delete, getCppPointer, isValid
        from backend.qml_root_reference import MainRootReference, install_main_root_reference
        prior = QGuiApplication.keyboardModifiers()
        real = QTest.keyEvent
        previous_engine = getattr(self.app, '_gg_qml_engine', None)
        self.assertIsNone(getattr(self.app, '_gg_main_root_anchor', None))
        self.app._gg_qml_engine = self.engine
        anchor = install_main_root_reference(self.app, self.engine, self.main)
        original_main_identity = getCppPointer(self.main)[0]

        class AnchoredHost(type(self.host)):
            _qml_root = MainRootReference()
        host = AnchoredHost()
        host._qml_root = self.main
        host._external_embed = None
        window = self.extra_dialog(title='Disposable location fixture', parent=self.main)
        host._desk_window_title = 'Disposable location fixture'
        host._desk_dialog_target = window
        try:
            real(QTest.KeyAction.Shortcut, window, Qt.Key.Key_unknown, Qt.AltModifier)
            calls = []

            def destroys(action, target, key, modifiers):
                calls.append((target, key, modifiers))
                real(action, target, key, modifiers)
                if key == Qt.Key.Key_L:
                    delete(window)
            with patch.object(QTest, 'keyEvent', side_effect=destroys):
                with self.assertRaisesRegex(RuntimeError, 'DESKTOP_WINDOW_UNAVAILABLE'):
                    host._desk_send_key('Ctrl+L')
            self.assertFalse(isValid(window))
            self.assertEqual(QGuiApplication.keyboardModifiers(), Qt.AltModifier)
            self.assertEqual(len(calls), 2)
            current = host._qml_root
            self.assertTrue(isValid(current))
            self.assertEqual(getCppPointer(current)[0], original_main_identity)
            self.assertIs(calls[1][0], current)
            self.assertEqual(calls[1][1], Qt.Key.Key_unknown)
            self.assertEqual(current.property('mainClicks'), 0)
        finally:
            host._desk_window_title = ''
            host._desk_dialog_target = None
            self.windows.remove(window)
            self.main = host._qml_root
            self.host._qml_root = self.main
            if isValid(self.main):
                real(QTest.KeyAction.Shortcut, self.main, Qt.Key.Key_unknown, prior)
            del self.app._gg_main_root_anchor
            if previous_engine is None:
                del self.app._gg_qml_engine
            else:
                self.app._gg_qml_engine = previous_engine
            anchor.deleteLater()
            QTest.qWait(5)

    def test_folder_select_all_does_not_run_queued_unrelated_work(self):
        from PySide6.QtCore import QCoreApplication
        folder = self.main.findChild(QObject, 'realFolderDialog')
        folder.setProperty('currentFolder', QUrl.fromLocalFile(str(self.operator_root)))
        QMetaObject.invokeMethod(folder, 'open')
        QTest.qWait(80)
        try:
            window = self.host._desk_dialog_window('Folder fixture')
            self.assertEqual(self.run_command('KEY', title='Folder fixture', text='Ctrl+L')['reason_code'], 'KEYED')
            QTest.qWait(15)
            field = window.activeFocusItem()
            self.assertIsNotNone(field)
            self.assertTrue(field.property('text'))
            self.assertIn('TextField', field.metaObject().className())
            self.assertTrue(QMetaObject.invokeMethod(field, 'deselect'))
            self.assertFalse(field.property('selectedText'))
            queued = []
            QTimer.singleShot(0, lambda: queued.append('ordinary-queued-work'))
            command = self.command('KEY', title='Folder fixture', text='Ctrl+A')
            self.host._desk_bind_dialog(command)
            try:
                self.host._desk_send_key('Ctrl+A')
                self.assertEqual(field.property('selectedText'), field.property('text'))
                self.assertEqual(queued, [], 'Ctrl+A re-entered unrelated GUI work')
            finally:
                self.host._desk_release_dialog()
            QCoreApplication.processEvents()
            self.assertEqual(queued, ['ordinary-queued-work'])
            self.assertIs(self.host._desk_window(), self.main)
            self.assertEqual(self.main.property('mainClicks'), 0)
            self.assertEqual(self.dialog.property('presses'), 0)
        finally:
            QMetaObject.invokeMethod(folder, 'close')
            QTest.qWait(10)

    def test_actual_fallback_folder_dialog_ctrl_l_reveals_path_ctrl_a_selects(self):
        folder=self.main.findChild(QObject,'realFolderDialog')
        folder.setProperty('currentFolder',QUrl.fromLocalFile(str(self.operator_root)))
        QMetaObject.invokeMethod(folder,'open');QTest.qWait(80)
        try:
            window=self.host._desk_dialog_window('Folder fixture')
            def fields():
                items=[];pending=[window.contentItem()]
                while pending:
                    item=pending.pop();items.append(item)
                    self.assertLess(len(items),2000)
                    pending.extend(item.childItems())
                return [item for item in items
                        if item.isVisible() and item.property('text') is not None
                        and item.property('selectedText') is not None]
            self.assertEqual(len(fields()),0)
            result=self.run_command('KEY',title='Folder fixture',text='Ctrl+L')
            self.assertEqual(result['reason_code'],'KEYED');QTest.qWait(30)
            visible=fields();self.assertEqual(len(visible),1)
            field=visible[0];self.assertTrue(str(field.property('text')))
            result=self.run_command('KEY',title='Folder fixture',text='Ctrl+A')
            self.assertEqual(result['reason_code'],'KEYED');QTest.qWait(15)
            self.assertEqual(field.property('selectedText'),field.property('text'))
            self.assertEqual(self.run_command('KEY',title='Folder fixture',text='Backspace')['reason_code'],'KEYED')
            self.assertEqual(field.property('text'),'')
            from PySide6.QtCore import QPointF
            target=self.budget.path/'picked';target.mkdir()
            point=field.mapToItem(window.contentItem(),QPointF(field.width()/2,field.height()/2))
            typed=self.run_command('TYPE',title='Folder fixture',x=round(point.x()),y=round(point.y()),text=str(target))
            self.assertEqual(typed['reason_code'],'TYPED')
            self.assertEqual(field.property('text'),str(target))
            self.assertEqual(self.run_command('KEY',title='Folder fixture',text='Enter')['reason_code'],'KEYED')
            QTest.qWait(60)
            self.assertEqual(Path(folder.property('currentFolder').toLocalFile()),target)
            self.assertEqual(self.main.property('mainClicks'),0)
            self.assertEqual(self.dialog.property('presses'),0)
        finally:
            QMetaObject.invokeMethod(folder,'close');QTest.qWait(15)

LEGACY013_METHODS = 'def validate_command(value: Any) -> dict[str, Any]:\n    if not isinstance(value, dict):\n        raise DesktopOperatorError("COMMAND_NOT_OBJECT")\n    if value.get("schema") not in {SCHEMA_COMMAND, SCHEMA_WINDOW_COMMAND}:\n        raise DesktopOperatorError("COMMAND_SCHEMA_INVALID")\n    action = str(value.get("action") or "")\n    if action not in ACTIONS:\n        raise DesktopOperatorError("ACTION_INVALID")\n    command_id = str(value.get("command_id") or "")\n    if not command_id.startswith("deskop-"):\n        raise DesktopOperatorError("COMMAND_ID_INVALID")\n    name = str(value.get("name") or "")\n    text = value.get("text")\n    if text is None:\n        text = ""\n    if not isinstance(text, str):\n        raise DesktopOperatorError("TEXT_INVALID")\n    window_title = value.get("window_title", "")\n    if (not isinstance(window_title, str) or len(window_title) > 255\n            or any(unicodedata.category(ch) in {"Cc", "Cf"} for ch in window_title)):\n        raise DesktopOperatorError("WINDOW_TITLE_INVALID")\n    if (value["schema"] == SCHEMA_WINDOW_COMMAND) != bool(window_title):\n        raise DesktopOperatorError("WINDOW_SELECTOR_SCHEMA_REQUIRED")\n    if window_title and action == "REQUEST_TESTNET_APPROVAL":\n        raise DesktopOperatorError("WINDOW_SELECTOR_ACTION_INVALID")\n    visual = bool(value.get("visual", False))\n    if len(text) > 4000:\n        raise DesktopOperatorError("TEXT_TOO_LONG")\n    if len(name) > 120:\n        raise DesktopOperatorError("NAME_TOO_LONG")\n    try:\n        coord_x = int(value.get("x") or 0)\n        coord_y = int(value.get("y") or 0)\n    except (TypeError, ValueError) as exc:\n        raise DesktopOperatorError("COORD_INVALID") from exc\n    button = str(value.get("button") or "left")\n    if button not in BUTTONS:\n        raise DesktopOperatorError("BUTTON_INVALID")\n    if (\n        action in {"CLICK", "HOVER", "MOVE"}\n        and not name\n        and not text\n        and coord_x == 0\n        and coord_y == 0\n    ):\n        raise DesktopOperatorError("TARGET_REQUIRED")\n    if action == "TYPE" and not text:\n        raise DesktopOperatorError("TEXT_REQUIRED")\n    if action == "KEY" and text not in KEYS:\n        raise DesktopOperatorError("KEY_INVALID")\n    if action == "FIND" and not name and not text:\n        raise DesktopOperatorError("FIND_REQUIRED")\n    authorization = _validate_task_scoped_authorization(\n        value.get("task_scoped_authorization")\n    )\n    plan_path = str(value.get(\'plan_path\') or \'\')\n    if action == \'REQUEST_TESTNET_APPROVAL\':\n        # A proposal is data only. It cannot carry, create or replay approval.\n        if (not plan_path or len(plan_path) > 4096 or \'\\x00\' in plan_path\n                or not Path(plan_path).is_absolute() or \'..\' in Path(plan_path).parts\n                or name or text or authorization is not None or visual or coord_x or coord_y):\n            raise DesktopOperatorError(\'TESTNET_PROPOSAL_INVALID\')\n    elif plan_path:\n        raise DesktopOperatorError(\'TESTNET_PROPOSAL_ACTION_REQUIRED\')\n    authority = (\n        _authority_fields({"task_scoped_authorization": authorization})\n        if authorization is not None\n        else _authority_fields({})\n    )\n    return {\n        "schema": SCHEMA_WINDOW_COMMAND if window_title else SCHEMA_COMMAND,\n        "command_id": command_id,\n        "action": action,\n        "name": name,\n        "text": text,\n        "x": coord_x,\n        "y": coord_y,\n        "button": button,\n        "risk_class": risk_class_for(action),\n        **authority,\n        "visible_cursor": True,\n        "visual": visual,\n        **({"window_title": window_title} if window_title else {}),\n        **({\'plan_path\': plan_path} if plan_path else {}),\n    }\n\ndef take_command(*, allow_window_target: bool = False) -> dict[str, Any] | None:\n    ensure_root()\n    path = ROOT / COMMAND_NAME\n    active = ROOT / ACTIVE_NAME\n    if active.is_file():\n        try:\n            command = validate_command(json.loads(active.read_text(encoding="utf-8")))\n            if command.get("window_title") and allow_window_target is not True:\n                write_result(make_result(command, ok=False, reason_code="DESKTOP_WINDOW_TARGET_UNSUPPORTED"))\n                return None\n            return command\n        except (OSError, json.JSONDecodeError, DesktopOperatorError):\n            try:\n                active.unlink()\n            except OSError:\n                pass\n            return None\n    if not path.is_file() or path.is_symlink():\n        return None\n    try:\n        raw = path.read_text(encoding="utf-8")\n        command = validate_command(json.loads(raw))\n    except (OSError, json.JSONDecodeError, DesktopOperatorError):\n        try:\n            path.unlink()\n        except OSError:\n            pass\n        return None\n    try:\n        os.replace(path, active)\n    except OSError:\n        return None\n    if command.get("window_title") and allow_window_target is not True:\n        write_result(make_result(command, ok=False, reason_code="DESKTOP_WINDOW_TARGET_UNSUPPORTED"))\n        return None\n    return command'

if __name__ == '__main__': unittest.main()
