"""Actual owned Qt picker, dense surroundings and versioned sparse selection."""
from __future__ import annotations
import io
import json
import time
import types
import unittest
from unittest.mock import patch

from tests import test_knowledge_material_dialog as fixture
from backend import desktop_operator as operator, sensitive_ui_guard
from PySide6.QtCore import QObject, QCoreApplication
from PySide6.QtQuick import QQuickItem

MEASUREMENTS = []


class PickerWalkTests(fixture.KnowledgeMaterialDialogTests):
    def setUp(self):
        super().setUp()
        self.scene = self.main.contentItem()
        self.operator_root = self.path / 'owned-operator'
        self.operator_root.mkdir()
        self.stack.enter_context(patch.object(operator, 'ROOT', self.operator_root))
        self.stack.enter_context(patch.object(sensitive_ui_guard, 'active', return_value=False))

    def command(self, action, **fields):
        key = fields.get('text') if action == 'KEY' else None
        schema = (operator.SCHEMA_MATERIAL_NAVIGATION_COMMAND if key in operator.MATERIAL_SELECTION_KEYS
                  else operator.SCHEMA_DIALOG_NAVIGATION_COMMAND if key in operator.DIALOG_NAVIGATION_KEYS
                  else operator.SCHEMA_WINDOW_COMMAND)
        return operator.validate_command(dict(schema=schema, command_id='deskop-owned-picker-walk027',
            action=action, window_title=fixture.TITLE, **fields))

    def run_owned(self, action, during=None, **fields):
        command = self.command(action, **fields)
        for name in (operator.ACTIVE_NAME, operator.RESULT_NAME):
            (self.operator_root / name).unlink(missing_ok=True)
        operator._write_exclusive(self.operator_root / operator.ACTIVE_NAME, operator._canonical(command))
        try:
            self.host._desk_start(command)
            self.host._desk_timer.stop()
            if during:
                during()
            for _ in range(600):
                if self.host._desk_job is None:
                    break
                self.host._desk_tick()
                self.host._desk_timer.stop()
                QCoreApplication.sendPostedEvents()
        except Exception as error:
            MEASUREMENTS.append({'dispatch_exception': type(error).__name__, 'action': action,
                                 'key': fields.get('text') if action == 'KEY' else ''})
            self.host._desk_finish(command, ok=False, **self.host._desk_failure_fields(error, 'COMMAND_START'))
        self.assertIsNone(self.host._desk_job)
        return json.loads((self.operator_root / operator.RESULT_NAME).read_text(encoding='utf-8'))

    def dense(self, count=650):
        for index in range(count):
            item = QQuickItem(self.scene)
            item.setObjectName('owned-dense-' + str(index))
            item.setWidth(1); item.setHeight(1)
            self.extra.append(item)

    def selected(self):
        value = self.expression(self.owner, 'selectedFiles.slice()')
        return value.toVariant() if hasattr(value, 'toVariant') else value

    def test_dense_find_snapshot_and_named_type_use_one_validation_per_walk(self):
        self.dense(); self.bound()
        original = self.host._desk_dialog_window
        calls = []
        def measured(*args, **kwargs):
            calls.append(1)
            return original(*args, **kwargs)
        with patch.object(self.host, '_desk_dialog_window', measured):
            start = time.monotonic()
            found = self.host._desk_find('knowledgePickerLocation')
            elapsed = time.monotonic() - start
        self.assertIs(found, self.owner.property('locationField'))
        self.assertLessEqual(len(calls), 2)
        self.host._desk_release_dialog()
        result = self.run_owned('FIND', name='knowledgePickerLocation')
        from shiboken6 import isValid
        self.assertTrue(isValid(self.main)); self.assertTrue(isValid(self.engine))
        self.assertLessEqual(len(self.host._desk_visible_walk_refs), 2048)
        self.assertTrue(result['ok'], result)
        self.assertTrue(any('knowledgePickerLocation' in row for row in result['names']))
        result = self.run_owned('SNAPSHOT')
        self.assertTrue(result['ok'], result)
        self.assertTrue(any('knowledgePickerLocation' in row for row in result['names']))
        self.assertFalse(any('outsideKnowledgeInput' in row for row in result['names']))
        self.assertEqual(self.run_owned('KEY', text='Ctrl+L')['reason_code'], 'KEYED')
        self.assertEqual(self.run_owned('KEY', text='Ctrl+A')['reason_code'], 'KEYED')
        before = self.owner.property('locationField').property('text')
        result = self.run_owned('TYPE', name='knowledgePickerLocation', text='owned')
        self.assertEqual(result['reason_code'], 'TYPED', result)
        after = self.owner.property('locationField').property('text')
        self.assertEqual(after.replace('owned', '', 1), before)
        self.assertEqual(self.main.findChild(QObject, 'outsideKnowledgeInput').property('text'), '')
        MEASUREMENTS.append({'scope': 'owned650-node scene', 'find_seconds': round(elapsed, 6),
                             'full_scene_validations_in_find': len(calls), 'find_snapshot_named_type': 'PASS'})

    def test_sparse_ctrl_navigation_preserves_selection_and_imports_exact_batch(self):
        for name in ('three.txt', 'four.txt', 'five.txt'):
            (self.selection_dir / name).write_text('Owned sparse selection.', encoding='utf-8')
        self.bound()
        view = self.owner.findChild(QObject, 'knowledgePickerFileList')
        self.wait(lambda: view.property('count') == 5)
        view.forceActiveFocus()
        self.host._desk_release_dialog()
        self.assertEqual(self.run_owned('KEY', text='Space')['reason_code'], 'KEYED')
        first = self.selected()
        self.assertEqual(len(first), 1)
        focus = self.host._desk_input_focus(self.main)
        from PySide6.QtQml import qmlContext
        MEASUREMENTS.append({'focus_before_ctrl': focus.objectName(), 'focus_url': qmlContext(focus).baseUrl().fileName()})
        for key in ('Ctrl+ArrowDown', 'Ctrl+ArrowDown'):
            outcome = self.run_owned('KEY', text=key)
            self.assertEqual(outcome['reason_code'], 'KEYED', outcome)
            self.assertEqual(self.selected(), first)
        self.assertEqual(view.property('currentIndex'), 2)
        self.assertEqual(self.run_owned('KEY', text='Space')['reason_code'], 'KEYED')
        selected = self.selected()
        self.assertEqual(len(selected), 2)
        for key, index in (('Ctrl+Home', 0), ('Ctrl+End', 4), ('Ctrl+ArrowUp', 3)):
            self.assertEqual(self.run_owned('KEY', text=key)['reason_code'], 'KEYED')
            self.assertEqual(view.property('currentIndex'), index)
            self.assertEqual(self.selected(), selected)
        self.assertEqual(self.run_owned('KEY', text='Enter')['reason_code'], 'KEYED')
        self.assertEqual(self.host.imports, [selected])
        self.assertFalse(self.owner.property('visible'))

    def test_changed_owner_and_private_state_reject_before_named_typing(self):
        self.dense(); self.bound()
        field = self.owner.property('locationField')
        before = field.property('text')
        self.host._desk_release_dialog()
        result = self.run_owned('TYPE', name='knowledgePickerLocation', text='never',
            during=lambda: self.owner.setProperty('parentWindow', self.foreign))
        self.assertFalse(result['ok'], result)
        self.assertEqual(field.property('text'), before)
        self.assertEqual(self.main.findChild(QObject, 'outsideKnowledgeInput').property('text'), '')

    def test_material_keys_reject_location_editor_and_general_main(self):
        self.bound(); self.host._desk_send_key('Ctrl+L')
        field = self.owner.property('locationField'); before = field.property('text')
        with self.assertRaisesRegex(RuntimeError, 'DESKTOP_DIALOG_NAVIGATION_REQUIRED'):
            self.host._desk_send_key('Ctrl+ArrowDown')
        self.assertEqual(field.property('text'), before)
        self.host._desk_release_dialog()
        self.host._external_embed = types.SimpleNamespace(key=lambda _: self.fail('GENERAL_EMBED_INPUT'))
        try:
            with self.assertRaisesRegex(RuntimeError, 'DESKTOP_DIALOG_NAVIGATION_REQUIRED'):
                self.host._desk_send_key('Ctrl+ArrowDown')
        finally:
            self.host._external_embed = None

    def test_v4_exact_title_keys_and_legacy_schemas_fail_closed(self):
        for key in operator.MATERIAL_SELECTION_KEYS:
            value = self.command('KEY', text=key)
            self.assertEqual(value['schema'], operator.SCHEMA_MATERIAL_NAVIGATION_COMMAND)
            self.assertEqual(value['action_authority'], 'NONE')
            with patch.object(operator, 'submit', return_value={'ok': True}) as submit, \
                 patch.object(operator.task_scoped_action_grant, 'runtime_authorize_effect', return_value=None), \
                 __import__('contextlib').redirect_stdout(io.StringIO()):
                self.assertEqual(operator.main(['--window-title', fixture.TITLE, 'key', key]), 0)
            self.assertEqual(submit.call_args.args[0]['schema'], operator.SCHEMA_MATERIAL_NAVIGATION_COMMAND)
            for changed in (dict(value, schema=operator.SCHEMA_COMMAND, window_title=''),
                            dict(value, schema=operator.SCHEMA_WINDOW_COMMAND),
                            dict(value, schema=operator.SCHEMA_DIALOG_NAVIGATION_COMMAND),
                            dict(value, window_title='Other owned client'), dict(value, window_title='Popup folder'),
                            dict(value, text='Ctrl+A'), dict(value, action='TYPE')):
                with self.assertRaises(operator.DesktopOperatorError):
                    operator.validate_command(changed)
        command = self.command('KEY', text='Ctrl+ArrowDown')
        operator._write_exclusive(self.operator_root / operator.COMMAND_NAME, operator._canonical(command))
        self.assertIsNone(operator.take_command(allow_window_target=True))
        result = json.loads((self.operator_root / operator.RESULT_NAME).read_text())
        self.assertEqual(result['reason_code'], 'DESKTOP_DIALOG_NAVIGATION_UNSUPPORTED')


def load_tests(loader, tests, pattern):
    # Existing fixture tests retain their own module; run each new case once.
    return unittest.TestSuite(PickerWalkTests(name) for name in sorted(PickerWalkTests.__dict__) if name.startswith('test_'))
