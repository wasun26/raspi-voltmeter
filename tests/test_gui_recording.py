"""Exercise recording controls on a real offscreen Qt window."""
import csv
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PyQt6.QtWidgets import QApplication
from PyQt6.QtCore import QEvent, QLocale, Qt
from core.acquisition import AcquisitionManager
from core.recording import CsvRecorder
from gui.main_window import MainWindow
from hardware.adc import MockAdc
from gui.recording_settings import RecordingSettingsDialog
from config import load_adc_preferences, load_recording_settings, save_recording_settings
from gui.adc_settings import AdcSettingsDialog
from app_update import UpdateInfo
from app_version import APP_NAME, APP_VERSION
from gui.update_dialog import UpdateDialog


class RecordingUiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        gain_save = patch("gui.main_window.save_gain_settings")
        gain_save.start()
        self.addCleanup(gain_save.stop)
        self.temp = tempfile.TemporaryDirectory()
        self.adc = MockAdc(single_ended=False, gain=64)
        self.recorder = CsvRecorder(self.temp.name, [(0, 1)], self.adc)
        self.acq = AcquisitionManager(self.adc, [(0, 1)], sample_rate=30, recorder=self.recorder)
        self.win = MainWindow(self.acq)
        self.addCleanup(self.temp.cleanup)
        self.addCleanup(self.dispose_window)

    def dispose_window(self):
        self.win.close()
        self.win.deleteLater()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)

    def wait_for_saved(self, minimum=1):
        deadline = time.monotonic() + 3
        while self.acq.recorder.saved_count < minimum and time.monotonic() < deadline:
            self.app.processEvents()
            time.sleep(0.01)
        self.assertGreaterEqual(self.acq.recorder.saved_count, minimum)
        self.win._update_ui()

    def test_recording_fields_stay_aligned_when_sample_count_grows(self):
        self.win.show()
        fields = (self.win.folder_field, self.win.file_field)
        self.recorder.saved_count = 999
        self.win._update_ui()
        self.app.processEvents()
        original = [(field.x(), field.width()) for field in fields]
        self.assertEqual(original[0], original[1])

        self.recorder.saved_count = 1_000_000
        self.win._update_ui()
        self.app.processEvents()
        self.assertIn("1,000,000", self.win.saved_count_label.text())
        self.assertEqual([(field.x(), field.width()) for field in fields], original)

    def test_application_waits_for_start_measurement(self):
        import main

        windows = []

        def open_window(**kwargs):
            window = MainWindow(**kwargs)
            windows.append(window)
            self.addCleanup(window.close)
            return window

        def exercise_window():
            window = windows[0]
            self.assertEqual(self.app.applicationDisplayName(), APP_NAME)
            self.assertEqual(self.app.applicationVersion(), APP_VERSION)
            self.assertEqual(window.windowTitle(), f"{APP_NAME} v{APP_VERSION}")
            self.assertFalse(window.acq._running)
            self.assertIsNone(window.acq.recorder.path)
            self.assertEqual(list(window.channel_checks), [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9)])
            self.assertEqual(len(window.curves), 5)
            self.assertEqual(window.start_btn.text(), "Start measurement")
            window.start_btn.click()
            self.assertTrue(window.acq._running)
            return 0

        settings = dict(main.DEFAULT["recording"], directory=self.temp.name)
        with patch.object(main, "QApplication", return_value=self.app), \
             patch.object(self.app, "exec", side_effect=exercise_window), \
             patch.object(main, "MainWindow", side_effect=open_window), \
             patch.object(main, "create_adc", return_value=(self.adc, None)), \
             patch.object(main, "load_adc_preferences", return_value={"type": "auto", "data_rates": {}}), \
             patch.object(main, "load_recording_settings", return_value=settings), \
             self.assertRaises(SystemExit) as exited:
            main.main()
        self.assertEqual(exited.exception.code, 0)

    def test_adc_settings_save_independent_rates_and_request_restart(self):
        path = Path(self.temp.name) / "adc_settings.json"
        self.win.adc_preferences = {"type": "ads1263", "data_rates": {}}
        self.win._update_ui()

        def configure(dialog):
            self.assertEqual(dialog.data_rate.currentText(), "Board default (400 SPS)")
            dialog.data_rate.setCurrentIndex(dialog.data_rate.findData(100))
            dialog.board.setCurrentIndex(dialog.board.findData("ads1256"))
            self.assertEqual(dialog.data_rate.currentText(), "Board default (30 SPS)")
            dialog.data_rate.setCurrentIndex(dialog.data_rate.findData(50))
            dialog.board.setCurrentIndex(dialog.board.findData("ads1263"))
            self.assertEqual(dialog.data_rate.currentData(), 100)
            dialog.board.setCurrentIndex(dialog.board.findData("ads1256"))
            return 1

        with patch("config.ADC_SETTINGS_PATH", path), patch.object(AdcSettingsDialog, "exec", configure):
            self.assertTrue(self.win.adc_settings_action.isEnabled())
            self.win._show_adc_settings()
        self.assertTrue(self.win.adc_restart_requested)
        self.assertEqual(load_adc_preferences(path), {
            "type": "ads1256", "data_rates": {"ads1263": 100, "ads1256": 50},
        })
        self.assertFalse(self.acq._running)
        self.assertIsNone(self.recorder.path)

    def test_required_adc_failure_blocks_measurement_but_leaves_settings_available(self):
        window = MainWindow(self.acq, adc_preferences={"type": "ads1256", "data_rates": {}},
                            adc_error="ADS1256 initialization failed")
        self.addCleanup(window.close)
        self.assertFalse(window.start_btn.isEnabled())
        self.assertTrue(window.adc_settings_action.isEnabled())
        window._toggle()
        self.assertFalse(self.acq._running)

    def test_application_uses_saved_board_and_its_data_rate(self):
        import main

        for board, pairs in (("ads1256", [(0, 1)]),
                             ("ads1263", [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9)])):
            with self.subTest(board=board):
                preferences = {"type": board, "data_rates": {"ads1256": 50, "ads1263": 100}}
                settings = dict(main.DEFAULT["recording"], directory=self.temp.name)
                window = Mock()
                window.update_requested = False
                window.adc_restart_requested = False
                with patch.object(main, "QApplication", return_value=self.app), \
                     patch.object(self.app, "exec", return_value=0), \
                     patch.object(main, "MainWindow", return_value=window) as open_window, \
                     patch.object(main, "create_adc", return_value=(self.adc, None)) as create_adc, \
                     patch.object(main, "load_adc_preferences", return_value=preferences), \
                     patch.object(main, "load_recording_settings", return_value=settings), \
                     self.assertRaises(SystemExit):
                    main.main()
                self.assertEqual(create_adc.call_args.args[0]["type"], board)
                self.assertEqual(create_adc.call_args.args[0]["data_rate"], preferences["data_rates"][board])
                self.assertEqual(open_window.call_args.kwargs["acquisition_manager"].channels, pairs)

    def test_specimen_selection_reads_fixed_pairs_and_rotates_csv(self):
        first, second, third = (0, 1), (2, 3), (4, 5)
        checks = self.win.channel_checks
        checks[first].setChecked(False)
        self.assertFalse(self.win.apply_channels_btn.isEnabled())
        self.assertEqual(self.acq.channels, [first])
        for pair in (third, second, first):
            checks[pair].setChecked(True)
        self.win.apply_channels_btn.click()
        self.assertEqual(self.acq.channels, [first, second, third])
        with patch.object(self.adc, "read_voltage", wraps=self.adc.read_voltage) as read:
            self.win.start_btn.click()
            self.wait_for_saved()
            self.assertTrue(all(not check.isEnabled() for check in checks.values()))
            self.win.start_btn.click()
            self.assertEqual([call.args[0] for call in read.call_args_list[:3]], [first, second, third])
        self.assertIn("EX2", self.win.voltage_label.text())
        old_path = self.acq.recorder.path
        old_contents = old_path.read_bytes()

        checks[second].setChecked(False)
        self.win.apply_channels_btn.click()
        self.assertEqual(self.acq.channels, [first, third])
        self.assertEqual(list(self.win.curves), [first, third])
        self.assertIn("Sequential scan", self.win.source_label.text())
        self.assertEqual(self.win.voltage_label.text(), "-- mV")
        with patch.object(self.adc, "read_voltage", wraps=self.adc.read_voltage) as read:
            self.win.start_btn.click()
            self.wait_for_saved()
            self.win.start_btn.click()
            self.assertEqual([call.args[0] for call in read.call_args_list],
                             [first, third] * self.acq.recorder.saved_count)
        self.assertIn("EX1", self.win.voltage_label.text())
        self.assertNotIn("EX2", self.win.voltage_label.text())
        self.assertIn("EX3", self.win.voltage_label.text())
        self.assertEqual(old_path.read_bytes(), old_contents)
        with self.acq.recorder.path.open(newline="") as handle:
            row = next(csv.DictReader(handle))
        self.assertIn("AD0-AD1_mV", row)
        self.assertIn("AD4-AD5_mV", row)
        self.assertIn("AD4-AD5_conversion_unix_s", row)
        self.assertNotIn("AD2-AD3_mV", row)

    def test_pause_saves_in_progress_scan_before_channels_can_change(self):
        entered = threading.Event()
        read_voltage = self.adc.read_voltage

        def read_while_pausing(channel):
            entered.set()
            self.acq._stop_event.wait(timeout=2)
            return read_voltage(channel)

        with patch.object(self.adc, "read_voltage", side_effect=read_while_pausing):
            self.win.start_btn.click()
            self.assertTrue(entered.wait(timeout=2))
            self.win.start_btn.click()
        self.assertEqual(self.recorder.saved_count, 1)
        self.assertIsNone(self.acq.pending_recording)
        self.win.channel_checks[(4, 5)].setChecked(True)
        self.assertTrue(self.win.apply_channels_btn.isEnabled())

    def test_graph_layout_switches_during_measurement_and_keeps_history(self):
        first, second, third = (0, 1), (2, 3), (4, 5)
        self.win.show()
        self.app.processEvents()
        for ch in (second, third):
            self.win.channel_checks[ch].setChecked(True)
        self.win.apply_channels_btn.click()
        self.assertEqual(self.win.graph_layout_combo.currentText(), "Separate by channel")
        self.assertEqual(self.win.plot_layout.count(), 3)

        self.win.channel_checks[second].setChecked(False)
        self.win.apply_channels_btn.click()
        self.assertEqual(self.win.plot_layout.count(), 2)
        self.assertEqual(list(self.win.curves), [first, third])
        self.win.start_btn.click()
        self.wait_for_saved(2)
        recorder = self.acq.recorder
        path = recorder.path
        history_start = self.win._start_ts
        self.assertIsNotNone(history_start)

        self.win.graph_layout_combo.setCurrentIndex(1)
        self.assertEqual(self.win.plot_layout.count(), 1)
        self.assertEqual(list(self.win.curves), [first, third])
        self.assertIn("EX1", self.win.graph_legend.text())
        self.assertIn("EX3", self.win.graph_legend.text())
        self.assertNotIn("EX2", self.win.graph_legend.text())
        self.assertEqual(self.win._start_ts, history_start)
        self.assertTrue(self.acq._running)
        self.assertIs(self.acq.recorder, recorder)
        self.wait_for_saved(recorder.saved_count + 1)
        self.assertEqual(recorder.path, path)

        self.win.graph_layout_combo.setCurrentIndex(0)
        self.assertEqual(self.win.plot_layout.count(), 2)
        self.assertEqual(self.win._start_ts, history_start)
        self.assertTrue(self.win.graph_legend.isHidden())
        self.win.start_btn.click()

    def test_auto_gain_switch_is_queued_and_visible_in_collection_mode(self):
        self.win.gain_combo.setCurrentIndex(0)
        self.assertEqual(self.adc.gain, 64)  # UI never accesses hardware directly.
        self.win.start_btn.click()
        self.wait_for_saved(2)
        self.assertTrue(self.acq.auto_gain.enabled)
        self.assertEqual(self.adc.gain, 1)
        self.assertIn("Auto x1", self.win.range_label.text())
        self.win._set_collection_mode(True)
        self.assertIn("Auto x1", self.win.footer_adc.text())
        self.assertIn("Collection", self.win.footer_state.text())
        self.assertFalse(self.win.gain_combo.isEnabled())

    def test_footer_survives_deferred_deletion_and_layout_changes(self):
        self.win.show()
        footer = self.win.statusBar()
        # Replacing a status bar schedules the old one and its labels for deletion.
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.win._update_ui()
        self.assertIn("MockAdc", self.win.footer_adc.text())
        self.win.start_btn.click()
        self.wait_for_saved(2)
        self.win._set_collection_mode(True)
        self.win._reset_panel_layout()
        self.app.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        self.app.processEvents()
        self.win._update_ui()
        self.assertIs(self.win.statusBar(), footer)
        self.assertTrue(footer.isVisible())
        self.assertIn("Collection | Recording", self.win.footer_state.text())
        self.assertIn("CSV:", self.win.footer_saved.text())
        self.win._set_collection_mode(False)
        self.win._update_ui()
        self.assertIn("Live | Recording", self.win.footer_state.text())

    def test_update_closes_file_and_can_resume_after_failed_install(self):
        self.win.start_btn.click()
        self.wait_for_saved(2)
        old_file = self.recorder.path
        self.assertTrue(self.win.prepare_for_update())
        self.assertFalse(self.acq._running)
        original = old_file.read_bytes()
        self.win.resume_after_failed_update()
        self.wait_for_saved(1)
        self.win.start_btn.click()
        self.assertEqual(old_file.read_bytes(), original)
        self.assertNotEqual(self.acq.recorder.path, old_file)

    def test_update_waits_for_pending_storage_sample(self):
        self.acq.pending_recording = (1.0, {(0, 1): 0.01}, 1.0)
        self.assertFalse(self.win.prepare_for_update())
        self.assertIn("waiting for storage", self.win.update_error_detail)

    def test_update_button_checks_then_restarts_after_install(self):
        self.win.show()
        info = UpdateInfo("a" * 40, "b" * 40, True, False, APP_VERSION, "1.1.0")
        with patch("gui.update_dialog.check_for_update", return_value=info), \
             patch("gui.update_dialog.install_update") as install:
            dialog = UpdateDialog(self.win)
            deadline = time.monotonic() + 2
            while not dialog.update_button.isEnabled() and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertTrue(dialog.update_button.isEnabled())
            self.assertEqual(self.win.windowTitle(), f"{APP_NAME} v{APP_VERSION}")
            self.assertEqual(dialog.windowTitle(), f"Update {APP_NAME}")
            self.assertIn(f"v{APP_VERSION}", dialog.status.text())
            self.assertIn("v1.1.0", dialog.status.text())
            dialog.update_button.click()
            deadline = time.monotonic() + 2
            while not self.win.update_requested and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
        self.assertTrue(self.win.update_requested)
        install.assert_called_once()

    def test_pause_resume_copy_and_folder_change_preserve_data(self):
        self.win._update_ui()
        self.assertIn("SIMULATED DATA", self.win.source_label.text())
        self.win.start_btn.click()
        self.wait_for_saved(2)
        self.assertFalse(self.win.change_folder_btn.isEnabled())
        self.win.copy_path_btn.click()
        self.assertEqual(self.app.clipboard().text(), str(self.recorder.path))
        with patch("gui.main_window.QDesktopServices.openUrl", return_value=True) as open_url:
            self.win.open_folder_btn.click()
            self.assertEqual(Path(open_url.call_args[0][0].toLocalFile()), self.recorder.directory)
        self.win.start_btn.click()
        self.assertFalse(self.acq._running)
        count = self.recorder.saved_count
        first_path = self.recorder.path
        self.win._update_ui()
        self.assertIn("Paused", self.win.recording_label.text())
        self.assertEqual(self.recorder.saved_count, count)
        self.win.start_btn.click()
        self.wait_for_saved(count + 1)
        self.win.start_btn.click()
        self.assertEqual(self.recorder.path, first_path)
        original = first_path.read_bytes()
        destination = Path(self.temp.name) / "new folder"
        with patch("gui.main_window.QFileDialog.getExistingDirectory", return_value=str(destination)):
            self.win.change_folder_btn.click()
        self.assertEqual(self.acq.recorder.directory, destination)
        self.assertEqual(self.acq.recorder.saved_count, 0)
        self.win.start_btn.click()
        self.wait_for_saved()
        self.win.start_btn.click()
        self.assertEqual(first_path.read_bytes(), original)
        with self.acq.recorder.path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual(len(rows), self.acq.recorder.saved_count)
        self.assertEqual(rows[0]["sequence"], "1")

    def test_write_error_shows_retry_status_while_acquisition_waits(self):
        with patch.object(self.recorder, "write", side_effect=OSError("disk full")):
            self.win.start_btn.click()
            deadline = time.monotonic() + 2
            while not self.acq.recording_retrying and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.app.processEvents()
            self.assertTrue(self.acq.recording_retrying)
            self.assertTrue(self.acq._running)
            self.assertIn("retrying", self.win.recording_label.text())
            self.assertEqual(self.win.voltage_label.text(), "STORAGE RETRY")
            self.assertTrue(self.win.start_btn.isEnabled())
            self.assertFalse(self.win.change_folder_btn.isEnabled())
            self.win.start_btn.click()
        self.win._update_ui()
        self.assertFalse(self.acq._running)
        self.assertIsNotNone(self.acq.pending_recording)
        self.assertIn("unsaved sample", self.win.recording_label.text())
        self.assertEqual(self.recorder.saved_count, 0)
        self.assertIsNone(self.recorder.last_saved_timestamp)
        self.win.start_btn.click()
        self.wait_for_saved(1)
        self.win.start_btn.click()
        self.assertIsNone(self.acq.pending_recording)
        with self.recorder.path.open(newline="") as handle:
            self.assertEqual(list(csv.DictReader(handle))[0]["sequence"], "1")

    def test_cancel_or_invalid_folder_keeps_current_session(self):
        self.win._update_ui()
        with patch("gui.main_window.QFileDialog.getExistingDirectory", return_value=""):
            self.win.change_folder_btn.click()
        self.assertIs(self.acq.recorder, self.recorder)
        blocked = Path(self.temp.name) / "file"
        blocked.write_text("keep")
        with patch("gui.main_window.QFileDialog.getExistingDirectory", return_value=str(blocked)), \
             patch("gui.main_window.QMessageBox.warning") as warning:
            self.win.change_folder_btn.click()
        warning.assert_called_once()
        self.assertIs(self.acq.recorder, self.recorder)
        self.assertEqual(blocked.read_text(), "keep")

    def test_movable_panels_preserve_recording_and_reset_layout(self):
        self.win.show()
        self.app.processEvents()
        self.assertEqual([a.text() for a in self.win.menuBar().actions()], ["&File", "&View", "&Help"])
        self.win.measurement_action.trigger()
        self.wait_for_saved(2)
        self.win.recording_dock.setFloating(True)
        self.assertTrue(self.win.recording_dock.isFloating())
        self.win.recording_dock.close()
        count = self.recorder.saved_count
        self.wait_for_saved(count + 1)
        self.assertTrue(self.acq._running)
        self.win.recording_dock.setFloating(False)
        self.win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, self.win.recording_dock)
        self.win.recording_dock.show()
        self.app.processEvents()
        self.win.tabifyDockWidget(self.win.measurement_dock, self.win.recording_dock)
        self.assertIn(self.win.recording_dock, self.win.tabifiedDockWidgets(self.win.measurement_dock))
        self.win._reset_panel_layout()
        self.app.processEvents()
        for dock in (self.win.measurement_dock, self.win.recording_dock, self.win.chart_dock):
            self.assertFalse(dock.isFloating())
            self.assertFalse(dock.isHidden())
        self.assertFalse(self.win.tabifiedDockWidgets(self.win.measurement_dock))
        self.win.measurement_action.trigger()
        with self.recorder.path.open(newline="") as handle:
            self.assertEqual(len(list(csv.DictReader(handle))), self.recorder.saved_count)

    def test_recording_error_reopens_closed_recording_dock(self):
        self.win.show()
        self.win.recording_dock.close()
        self.assertTrue(self.win.recording_dock.isHidden())
        self.acq.recording_error = RuntimeError("disk full")
        self.win._update_ui()
        self.assertFalse(self.win.recording_dock.isHidden())
        self.assertFalse(self.win.measurement_action.isEnabled())

    def test_settings_apply_remember_and_rotation_preserve_old_session(self):
        self.win.start_btn.click()
        self.wait_for_saved(2)
        self.assertFalse(self.win.recording_settings_action.isEnabled())
        self.win.start_btn.click()
        original_path = self.recorder.path
        original = original_path.read_bytes()
        dialog = RecordingSettingsDialog(self.recorder, self.win)
        dialog.max_lines.setValue(2)
        dialog.prefix.setText("new_test")
        dialog.daily.setChecked(False)
        dialog.retry_interval.setValue(7)
        dialog.column_checks["unix_timestamp"].setChecked(False)
        dialog.column_checks["adc_source"].setChecked(False)
        preferences = Path(self.temp.name) / "settings.json"
        with patch("gui.main_window.RecordingSettingsDialog", return_value=dialog), \
             patch.object(dialog, "exec", return_value=dialog.DialogCode.Accepted), \
             patch("gui.main_window.save_recording_settings", side_effect=lambda opts: save_recording_settings(opts, preferences)):
            self.win.recording_settings_action.trigger()
        self.assertEqual(load_recording_settings(preferences)["max_data_lines"], 2)
        self.assertEqual(load_recording_settings(preferences)["retry_interval_sec"], 7)
        self.assertNotIn("unix_timestamp", load_recording_settings(preferences)["included_columns"])
        self.assertEqual(self.acq.recorder.saved_count, 0)
        self.win.start_btn.click()
        self.wait_for_saved(5)
        self.win.start_btn.click()
        files = sorted(Path(self.temp.name).glob("new_test_*.csv"))
        counts = []
        for path in files:
            with path.open(newline="") as handle:
                reader = csv.DictReader(handle)
                self.assertNotIn("unix_timestamp", reader.fieldnames)
                self.assertNotIn("adc_source", reader.fieldnames)
                self.assertIn("AD0-AD1_mV", reader.fieldnames)
                counts.append(len(list(reader)))
        self.assertTrue(all(0 < count <= 2 for count in counts))
        self.assertEqual(sum(counts), self.acq.recorder.saved_count)
        self.assertEqual(original_path.read_bytes(), original)
        self.assertIn("/ 2", self.win.file_info_label.text())

    def test_failed_preference_save_keeps_current_session(self):
        options = dict(self.recorder.options(), directory=self.temp.name)
        with patch("gui.main_window.save_recording_settings", side_effect=OSError("read only")), \
             patch("gui.main_window.QMessageBox.warning") as warning:
            self.assertFalse(self.win._apply_recording_settings(options, remember=True))
        self.assertIs(self.acq.recorder, self.recorder)
        warning.assert_called_once()

    def test_voltage_only_preset_replaces_detailed_columns_and_follows_channels(self):
        dialog = RecordingSettingsDialog(self.recorder, self.win)
        dialog._select_voltage_only()
        self.assertEqual(dialog.recording_options()["included_columns"], ["AD0-AD1_mV"])
        self.assertTrue(self.win._apply_recording_settings(dialog.recording_options()))
        self.win.channel_checks[(4, 5)].setChecked(True)
        self.win.apply_channels_btn.click()
        self.win.start_btn.click()
        self.wait_for_saved()
        self.win.start_btn.click()
        with self.acq.recorder.path.open(newline="") as handle:
            self.assertEqual(csv.DictReader(handle).fieldnames, ["AD0-AD1_mV", "AD4-AD5_mV"])

    def test_numeric_controls_use_ascii_digits_under_arabic_system_locale(self):
        previous = QLocale()
        QLocale.setDefault(QLocale("ar_EG"))
        other = None
        try:
            other = MainWindow(self.acq)
            other.rate_spin.setValue(1234)
            self.assertEqual(other.rate_spin.cleanText(), "1,234")
            dialog = RecordingSettingsDialog(self.recorder, other)
            dialog.max_lines.setValue(123456)
            dialog.min_free.setValue(5678)
            self.assertEqual(dialog.max_lines.cleanText(), "123,456")
            self.assertEqual(dialog.min_free.cleanText(), "5,678")
            self.assertEqual(dialog.min_free.suffix(), "")
            dialog.max_lines.lineEdit().setText("234,567")
            dialog.max_lines.interpretText()
            self.assertEqual(dialog.recording_options()["max_data_lines"], 234567)
            self.assertEqual(other.locale().zeroDigit(), "0")
            dialog.close()
        finally:
            if other is not None:
                other.close()
            QLocale.setDefault(previous)

    def test_collection_mode_stops_graph_work_without_losing_csv_rows(self):
        self.win.show()
        self.app.processEvents()
        self.win.start_btn.click()
        self.wait_for_saved(2)
        self.assertTrue(self.win._time_buffer)
        rate, gain = self.acq.sample_rate, self.adc.gain
        path = self.recorder.path
        self.win.collection_mode_action.trigger()
        self.assertTrue(self.win._collection_mode)
        self.assertEqual(self.win.voltage_label.text(), "DATA COLLECTION MODE")
        self.assertIs(self.win.voltage_label.parentWidget(), self.win.recording_group)
        self.assertEqual(self.win.timer.interval(), 3000)
        self.assertFalse(self.win._plot_active)
        self.assertFalse(self.win._time_buffer)
        self.assertTrue(self.win.chart_dock.isHidden())
        count = self.recorder.saved_count
        curve = self.win.curves[(0, 1)]
        with patch.object(curve, "setData", wraps=curve.setData) as draw, \
             patch.object(self.win, "_downsample", wraps=self.win._downsample) as downsample:
            self.wait_for_saved(count + 5)
            self.win._update_ui()
            draw.assert_not_called()
            downsample.assert_not_called()
        self.assertFalse(self.win._time_buffer)
        self.assertEqual(self.acq.sample_rate, rate)
        self.assertEqual(self.adc.gain, gain)
        self.assertIs(self.acq.recorder, self.recorder)
        self.win.measurement_action.trigger()
        self.assertEqual(self.win.voltage_label.text(), "COLLECTION MODE PAUSED")
        self.win.measurement_action.trigger()
        self.assertEqual(self.win.voltage_label.text(), "DATA COLLECTION MODE")
        self.win.collection_mode_action.trigger()
        self.app.processEvents()
        self.assertIn("mV", self.win.voltage_label.text())
        self.assertTrue(self.win._plot_active)
        self.assertEqual(self.win.timer.interval(), 100)
        count = self.recorder.saved_count
        self.wait_for_saved(count + 2)
        self.win.measurement_action.trigger()
        self.assertTrue(self.win._time_buffer)
        self.assertLess(self.win._time_buffer[0], 0.01)
        self.assertEqual(self.recorder.path, path)
        with path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([int(row["sequence"]) for row in rows], list(range(1, self.recorder.saved_count + 1)))

    def test_reset_layout_preserves_collection_mode_and_recording(self):
        self.win.show()
        self.app.processEvents()
        self.win.measurement_action.trigger()
        self.wait_for_saved(2)
        path = self.recorder.path
        self.win.collection_mode_action.trigger()
        self.win.recording_dock.setFloating(True)
        self.win.recording_dock.close()
        view_menu = self.win.menuBar().actions()[1].menu()
        reset_action = next(action for action in view_menu.actions()
                            if action.text() == "&Reset panel layout")
        reset_action.trigger()
        self.app.processEvents()
        self.assertTrue(self.win._collection_mode)
        self.assertTrue(self.win.collection_mode_action.isChecked())
        self.assertEqual(self.win.timer.interval(), 3000)
        self.assertFalse(self.win._plot_active)
        self.assertTrue(self.win.measurement_dock.isHidden())
        self.assertTrue(self.win.chart_dock.isHidden())
        self.assertFalse(self.win.recording_dock.isHidden())
        self.assertFalse(self.win.recording_dock.isFloating())
        self.assertTrue(self.acq._running)
        self.assertIs(self.acq.recorder, self.recorder)
        self.wait_for_saved(self.recorder.saved_count + 3)
        self.assertFalse(self.win._time_buffer)
        self.assertEqual(self.recorder.path, path)
        self.win.collection_mode_action.trigger()
        self.app.processEvents()
        for dock in (self.win.measurement_dock, self.win.recording_dock, self.win.chart_dock):
            self.assertFalse(dock.isHidden())
            self.assertFalse(dock.isFloating())
        self.win.measurement_action.trigger()
        with path.open(newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.assertEqual([int(row["sequence"]) for row in rows],
                         list(range(1, self.recorder.saved_count + 1)))

    def test_hidden_and_minimized_graph_skip_work_and_restore(self):
        self.win.show()
        self.app.processEvents()
        self.assertTrue(self.win._plot_active)
        self.win.chart_dock.close()
        self.app.processEvents()
        self.assertFalse(self.win._plot_active)
        self.win._on_data(time.time(), {(0, 1): 0.01})
        self.assertFalse(self.win._time_buffer)
        self.assertEqual(self.win.timer.interval(), 3000)
        self.win.chart_dock.show()
        self.app.processEvents()
        self.assertTrue(self.win._plot_active)
        self.win.showMinimized()
        self.app.processEvents()
        self.assertFalse(self.win._plot_active)
        self.win.showNormal()
        self.app.processEvents()
        self.assertTrue(self.win._plot_active)
        self.win.tabifyDockWidget(self.win.recording_dock, self.win.chart_dock)
        self.win.recording_dock.raise_()
        self.app.processEvents()
        self.assertFalse(self.win._plot_active)
        self.win.chart_dock.raise_()
        self.app.processEvents()
        self.assertTrue(self.win._plot_active)

    def test_collection_mode_reports_storage_retry_without_waiting_for_timer(self):
        self.win.show()
        self.win.collection_mode_action.trigger()
        with patch.object(self.recorder, "write", side_effect=OSError("disk full")):
            self.win.measurement_action.trigger()
            deadline = time.monotonic() + 2
            while not self.acq.recording_retrying and time.monotonic() < deadline:
                time.sleep(0.01)
            self.app.processEvents()
            self.assertIn("disk full", self.win.recording_label.text())
            self.assertTrue(self.win.measurement_action.isEnabled())
            self.assertTrue(self.acq._running)
            self.win.measurement_action.trigger()
        # Process the queued error signal; do not manually refresh or wait 3s.
        self.app.processEvents()
        self.assertFalse(self.acq._running)

    def test_collection_mode_can_be_enabled_on_startup(self):
        other = MainWindow(self.acq, collection_mode=True)
        try:
            other.show()
            self.app.processEvents()
            self.assertTrue(other._collection_mode)
            self.assertFalse(other._plot_active)
            self.assertEqual(other.timer.interval(), 3000)
        finally:
            other.close()


if __name__ == "__main__":
    unittest.main()
