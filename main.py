import sys
import os
from pathlib import Path
from PyQt6.QtCore import QLocale, QTimer
from PyQt6.QtWidgets import QApplication

from app_version import APP_NAME, APP_VERSION
from config import DEFAULT, adc_settings, default_channels, load_adc_preferences, load_recording_settings, load_gain_settings
from hardware.adc import validate_channels
from hardware.factory import adc_driver, create_adc, create_mock_adc
from core.acquisition import AcquisitionManager
from core.recording import CsvRecorder, columns_for_channels
from gui.main_window import MainWindow

def main():
    QLocale.setDefault(QLocale.c())
    recording_settings = load_recording_settings()
    try:
        adc_preferences = load_adc_preferences()
    except (ValueError, OSError) as exc:
        print(f"[main] Could not load ADC preferences: {exc}", file=sys.stderr)
        adc_preferences = {"type": DEFAULT["adc"]["type"], "data_rates": {}}
    settings = adc_settings(adc_preferences["type"])
    driver = adc_driver(settings["type"])
    rate = adc_preferences["data_rates"].get(driver.__name__.lower())
    if rate is not None:
        settings["data_rate"] = rate
    channels = default_channels(settings["type"])
    gain_settings = load_gain_settings(default_gain=settings["gain"])
    auto_settings = dict(DEFAULT["auto_gain"], enabled=gain_settings["auto"])
    auto_settings["max_gain"] = min(auto_settings["max_gain"], driver.max_gain)
    if gain_settings["gain"] > driver.max_gain:
        print(f"[main] Saved x{gain_settings['gain']} gain exceeds {driver.__name__} limits. "
              f"Using configured x{settings['gain']}.")
        gain_settings["gain"] = settings["gain"]
    settings["gain"] = auto_settings["min_gain"] if gain_settings["auto"] else gain_settings["gain"]
    adc_error = None
    try:
        validate_channels(channels, driver.input_count, settings["single_ended"])
        adc, fallback = create_adc(settings)
    except (RuntimeError, ValueError) as exc:
        adc_error = str(exc)
        adc = create_mock_adc(settings, driver)
        fallback = None
        print(f"[main] {adc_error}", file=sys.stderr)
    if adc_error is None:
        print(f"[main] ADC in use: {adc.__class__.__name__}")
    if fallback is not None:
        print(f"[main] Auto mode fallback: {fallback}")
    recording_settings["included_columns"] = columns_for_channels(
        recording_settings["included_columns"], channels)
    recorder = CsvRecorder(
        recording_settings.pop("directory"), channels, adc,
        DEFAULT.get("averaging", 1),
        **recording_settings,
    ) if DEFAULT.get("log_enabled", True) else None
    acq = AcquisitionManager(
        adc_device=adc,
        channels=channels,
        sample_rate=DEFAULT.get("sample_rate", 20),
        averaging=DEFAULT.get("averaging", 1),
        recorder=recorder,
        auto_gain=auto_settings,
    )

    print("[main] Before QApplication()")
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    print("[main] After QApplication()")
    win = MainWindow(
        acquisition_manager=acq,
        plot_window_sec=DEFAULT.get("plot_window_sec", 60),
        plot_max_points=DEFAULT.get("plot_max_points", 2000),
        collection_mode=DEFAULT.get("collection_mode_on_start", False),
        collection_ui_refresh_ms=DEFAULT.get("collection_ui_refresh_ms", 3000),
        adc_preferences=adc_preferences,
        adc_error=adc_error,
    )
    win.show()
    if os.environ.pop("VOLTMETER_STARTUP_UPDATE", ""):
        QTimer.singleShot(0, win.show_update_dialog)

    try:
        result = app.exec()
    finally:
        acq.stop()
        if acq.recorder is not None:
            acq.recorder.close()
        if hasattr(adc, "close"):
            adc.close()
    if win.update_requested or win.adc_restart_requested:
        os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve())])
    sys.exit(result)


if __name__ == "__main__":
    main()
