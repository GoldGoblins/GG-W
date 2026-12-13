"""Original rail geometry and opt-in information, in real owned Qt windows."""
import json
from PySide6.QtCore import QObject, QPoint, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from tests.test_telemetry_rail import TelemetryRailTests


class StatusLayoutTests(TelemetryRailTests):
    def named(self,name,kind=QQuickItem):
        value=self.rail.findChild(kind,name)
        self.assertIsNotNone(value,name)
        return value

    def rows(self):
        result=[];pending=[self.rail]
        while pending:
            item=pending.pop()
            if item.objectName()=='telemetrySessionRow':result.append(item)
            pending.extend(item.childItems())
        return result

    def seed_sessions(self):
        values=[dict(session_id='own-'+str(i),engine='GPT_TUI' if i%2==0 else 'GROK_TUI',label='session '+str(i)) for i in range(20)]
        self.rail.setProperty('chatSessionsJson',json.dumps(values))
        self.rail.setProperty('activeChatSession','own-0')
        self.app.processEvents()
        return values

    def click(self,item):
        point=item.mapToScene(item.boundingRect().center()).toPoint()
        self.assertTrue(self.window.contentItem().contains(point),str(point))
        QTest.mouseClick(self.window,Qt.LeftButton,Qt.NoModifier,point)
        self.app.processEvents()

    def test_used_fraction_does_not_invert_even_with_remaining_window(self):
        self.rail.setProperty('engineTarget','GPT_TUI')
        self.rail.setProperty('gptWalletJson',json.dumps(dict(limit_percent=77,limit_reset_label='original reset',rate_limit_windows=[dict(pool='CODEX',slot='primary',window_minutes=10080,used_percent=77,remaining_percent=23)])))
        self.app.processEvents()
        self.assertEqual(self.named('modelLimitLabel').property('text'),'LIMIT 77%')
        self.assertAlmostEqual(self.named('modelLimitFill').width()/self.named('modelLimitTrack').width(),.77)
        self.assertEqual(self.named('modelLimitReset').property('text'),'RESET original reset')
        self.assertIsNone(self.rail.findChild(QObject,'modelObservationDetails'))
        self.assertIsNone(self.rail.findChild(QObject,'modelObservationSummary'))
        self.assertEqual(self.named('modelUsageFrame').property('rightLegend'),'READY')
        self.assertFalse(self.warnings,self.warnings)

    def test_original_rows_are_first_and_clickable_without_information(self):
        values=self.seed_sessions();viewport=self.named('telemetrySessionViewport')
        self.assertFalse(self.rail.property('activityCoverageOpen'))
        self.assertFalse(self.named('activityCoveragePopup',QObject).property('visible'))
        rows=self.rows();self.assertEqual(len(rows),20)
        self.assertTrue(all(row.height()==18 for row in rows))
        positions=sorted(row.y() for row in rows)
        self.assertTrue(all(abs(b-a-24)<.1 for a,b in zip(positions,positions[1:])))
        self.assertEqual(positions[0],0)
        first=min(rows,key=lambda row:row.y());self.assertGreater(viewport.height(),18)
        selected=[];self.rail.chatSessionChosen.connect(lambda sid,engine:selected.append((sid,engine)))
        self.click(first)
        self.assertEqual(selected,[(values[0]['session_id'],values[0]['engine'])])
        self.assertFalse(self.warnings,self.warnings)

    def test_information_toggle_filters_only_its_popup_without_new_window(self):
        self.seed_sessions();toggle=self.named('activityCoverageInfoToggle')
        before=len(QGuiApplication.topLevelWindows());focus=self.app.focusWindow()
        self.click(toggle)
        QTest.qWait(180);self.app.processEvents()
        popup=self.named('activityCoveragePopup',QObject)
        self.assertTrue(popup.property('visible'));self.assertTrue(self.rail.property('activityCoverageOpen'))
        self.assertFalse(popup.property('modal'));self.assertFalse(popup.property('dim'))
        self.assertEqual(len(QGuiApplication.topLevelWindows()),before)
        self.assertIs(self.app.focusWindow(),focus)
        self.assertIn('20/20',self.named('activityCoverageCopy').property('text'))
        self.click(self.named('activityCoverageFilter'))
        self.assertIn('Sparade sessioner: 10 av 20',self.named('activityCoverageCopy').property('text'))
        self.assertEqual(len(self.rows()),20)
        self.click(toggle)
        self.assertFalse(popup.property('visible'));self.assertFalse(self.rail.property('activityCoverageOpen'))
        self.assertEqual(len(QGuiApplication.topLevelWindows()),before)
        self.assertFalse(self.warnings,self.warnings)
