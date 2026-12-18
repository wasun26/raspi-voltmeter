import json
import math
import os
from pathlib import Path
import tempfile


RECORDING_SETTINGS_PATH = Path(__file__).resolve().parent / "recording_settings.json"
GAIN_SETTINGS_PATH = Path(__file__).resolve().parent / "gain_settings.json"
ADC_SETTINGS_PATH = Path(__file__).resolve().parent / "adc_settings.json"

SPECIMEN_CHANNELS = {
    (0, 1): "EX1", (2, 3): "EX2", (4, 5): "EX3", (6, 7): "EX4", (8, 9): "EX5",
}
ADC_PROFILES = {
    "ads1263": {"spi_hz": 1_000_000, "gain": 1, "data_rate": 400, "expected_chip_id": 1},
    "ads1256": {"spi_hz": 20_000, "gain": 64, "data_rate": 30, "expected_chip_id": 3},
}

DEFAULT = {
    "adc": {
        "type": "auto",
        "spi_bus": 0,
        "spi_device": 0,
        "drdy_pin": 17,
        "reset_pin": 18,
        "cs_pin": 22,
        "vref": 2.5,
        "single_ended": False,
        "validate_chip_id": True,
        "mock_amplitude": 0.012,
        "mock_offset": 0.0,
    },
    "sample_rate": 30,
    "channels": None,  # Use all five ADS1263 pairs, or EX1 with ADS1256.
    "averaging": 1,
    "auto_gain": {
        "enabled": False,  # Select Auto in the GUI, or enable for unattended startup.
        "min_gain": 1,
        "max_gain": 64,
        "high_fraction": 0.8,
        "low_fraction": 0.2,
        "quiet_seconds": 10,
        "cooldown_seconds": 3,
    },
    "plot_window_sec": 60,
    "plot_max_points": 2000,
    "collection_mode_on_start": False,
    "collection_ui_refresh_ms": 3000,
    "log_enabled": True,
    # CSV is synced after every sample. Use an absolute path for an external drive.
    "log_dir": "logs",
    "recording": {
        "max_data_lines": 100000,  # Excludes the header; 0 means no line limit.
        "file_prefix": "voltmeter",
        "rotate_daily": True,
        "min_free_mb": 100,  # Stop when drive free space drops below this.
        "included_columns": None,  # Save only the enabled channels' voltage in mV by default.
        "retry_interval_sec": 5,  # Retry one pending sample; no unbounded queue.
    },
}


def load_recording_settings(path=RECORDING_SETTINGS_PATH):
    settings = dict(DEFAULT["recording"], directory=DEFAULT["log_dir"])
    if Path(path).exists():
        with Path(path).open(encoding="utf-8") as handle:
            saved = json.load(handle)
        if not isinstance(saved, dict):
            raise ValueError("Recording settings must be a JSON object")
        settings.update({key: saved[key] for key in settings if key in saved})
    return settings


def adc_settings(adc_type=None):
    overrides = DEFAULT["adc"]
    adc_type = adc_type or overrides["type"]
    profile = ADC_PROFILES["ads1256" if adc_type == "ads1256" else "ads1263"]
    return {**profile, **overrides, "type": adc_type}


def load_adc_preferences(path=None):
    path = ADC_SETTINGS_PATH if path is None else Path(path)
    if not path.exists():
        return {"type": DEFAULT["adc"]["type"], "data_rates": {}}
    saved = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(saved, dict) or saved.get("type") not in ("auto", "ads1256", "ads1263", "mock"):
        raise ValueError("Invalid saved ADC selection")
    rates = saved.get("data_rates", {})
    if not isinstance(rates, dict) or any(
        model not in ADC_PROFILES or type(rate) not in (int, float)
        or not math.isfinite(rate) or rate <= 0 for model, rate in rates.items()
    ):
        raise ValueError("Invalid saved ADC data rate")
    return {"type": saved["type"], "data_rates": rates}


def save_adc_preferences(settings, path=None):
    save_recording_settings(settings, ADC_SETTINGS_PATH if path is None else path)


def default_channels(adc_type):
    if DEFAULT["channels"] is not None:
        return list(DEFAULT["channels"])
    return [(0, 1)] if adc_type == "ads1256" else list(SPECIMEN_CHANNELS)


def load_gain_settings(path=GAIN_SETTINGS_PATH, default_gain=None):
    if default_gain is None:
        default_gain = adc_settings()["gain"]
    settings = {"auto": DEFAULT["auto_gain"]["enabled"], "gain": default_gain}
    if Path(path).exists():
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
        if (not isinstance(saved, dict) or not isinstance(saved.get("auto"), bool)
                or not isinstance(saved.get("gain"), int) or isinstance(saved.get("gain"), bool)
                or saved.get("gain") not in (1, 2, 4, 8, 16, 32, 64)):
            raise ValueError("Invalid saved gain settings")
        settings.update(auto=saved["auto"], gain=saved["gain"])
    return settings


def save_gain_settings(gain, path=GAIN_SETTINGS_PATH):
    save_recording_settings({"auto": gain is None, "gain": gain if gain is not None else 1}, path)


def save_recording_settings(settings, path=RECORDING_SETTINGS_PATH):
    """Replace saved preferences atomically without affecting measurement CSVs."""
    destination = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                         prefix=".recording_settings_", suffix=".tmp", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(settings, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
        if os.name == "posix":
            fd = os.open(destination.parent, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fsync(fd)
            finally:
                os.close(fd)
    finally:
        if temporary is not None and temporary.exists():
            temporary.unlink()
