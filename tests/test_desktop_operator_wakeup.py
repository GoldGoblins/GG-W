"""Recover an existing command when the filesystem notification is lost."""
import ast
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PySide6.QtCore import QCoreApplication, QEventLoop, QObject, QTimer
from backend import desktop_operator as operator
from backend.test_artifact_budget import ArtifactBudget


def host_method(name):
    source=Path(__file__).resolve().parents[1]/'backend/chat_surface_host.py'
    tree=ast.parse(source.read_text(encoding='utf-8-sig'))
    node=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name==name)
    node.decorator_list=[]
    namespace={}
    exec(compile(ast.fix_missing_locations(ast.Module(body=[node],type_ignores=[])),str(source),'exec'),namespace)
    return namespace[name]


class WatcherWithoutNotifications:
    def addPath(self,_path):pass


class WakeupTests(unittest.TestCase):
    def test_timer_claims_one_complete_command_without_watcher_or_sender_retry(self):
        app=QCoreApplication.instance() or QCoreApplication([])
        loop=QEventLoop()
        class Host(QObject):
            _arm_desktop_operator=host_method('_arm_desktop_operator')
            _poll_desktop_operator=host_method('_poll_desktop_operator')
            def __init__(self):
                super().__init__()
                self._fs=WatcherWithoutNotifications();self._desk_op_watch=None
                self._desk_job=None;self._desk_dispatching=False;self.received=[]
            def _desk_start(self,command):
                self.received.append(command)
                operator.write_result(operator.make_result(command,ok=True,reason_code='OBSERVED'))
                loop.quit()
        host=Host();deadline=QTimer();deadline.setSingleShot(True)
        deadline.timeout.connect(loop.quit)
        with tempfile.TemporaryDirectory(prefix='gg-desk-wakeup-') as directory:
            with ArtifactBudget(Path(directory)),patch.object(operator,'ROOT',Path(directory)):
                try:
                    host._arm_desktop_operator()
                    timer=host._desk_poll_timer
                    host._arm_desktop_operator()
                    self.assertIs(timer,host._desk_poll_timer)
                    command=operator.make_command('SNAPSHOT')
                    operator._write_exclusive(operator.ROOT/operator.COMMAND_NAME,operator._canonical(command))
                    deadline.start(1500);loop.exec()
                    self.assertEqual(host.received,[command])
                    self.assertFalse((operator.ROOT/operator.COMMAND_NAME).exists())
                    self.assertFalse((operator.ROOT/operator.ACTIVE_NAME).exists())
                    result=json.loads((operator.ROOT/operator.RESULT_NAME).read_text(encoding='utf-8'))
                    self.assertEqual(result['command_id'],command['command_id'])
                finally:
                    deadline.stop()
                    host._desk_poll_timer.stop()
        self.assertFalse(Path(directory).exists())


if __name__=='__main__':unittest.main()
