"""Native controls for Logiklabb. No QWebChannel method can start the miner."""
from PySide6.QtCore import QCoreApplication, QObject, Slot
from PySide6.QtQml import QmlElement

QML_IMPORT_NAME = "GG.Logiklabb"
QML_IMPORT_MAJOR_VERSION = 1


@QmlElement
class MiningControl(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        from backend.game_engine_mining import MiningSession
        self.session = MiningSession()
        self.destroyed.connect(self.session.stop)
        QCoreApplication.instance().aboutToQuit.connect(self.stop)

    @Slot(int, result='QVariantList')
    def capacity(self, profile):
        from backend.game_engine_mining import PROFILES
        return [PROFILES[profile][0]] if 0 <= profile < len(PROFILES) else []

    @Slot(bool, str, int, bool)
    def start(self, live, address, profile, shared):
        self.session.start(live, address, profile, shared)

    @Slot()
    def stop(self):
        self.session.stop()

    @Slot(result='QVariantMap')
    def poll(self):
        return self.session.poll()
