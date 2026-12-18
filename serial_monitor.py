"""Terminal monitor for Raspberry Pi ADC hardware or mock ADC."""
import argparse
import math
import signal
import sys
import threading
import time

from config import DEFAULT, SPECIMEN_CHANNELS, adc_settings, default_channels, load_recording_settings
from hardware.adc import full_scale_voltage, validate_channels
from hardware.factory import adc_driver, create_adc
from core.recording import CsvRecorder, channel_name, columns_for_channels
from core.auto_gain import AutoGain, read_scan

def parse_bool(value: str) -> bool:
    text = value.strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off"):
        return False
    raise argparse.ArgumentTypeError("expected true/false")


def select_unit(full_scale_v: float, unit: str):
    if unit and unit != "auto":
        if unit == "uV":
            return "uV", 1_000_000.0, 0
        if unit == "mV":
            return "mV", 1_000.0, 3
        return "V", 1.0, 6
    if full_scale_v <= 0.01:
        return "uV", 1_000_000.0, 0
    if full_scale_v <= 1.0:
        return "mV", 1_000.0, 4
    return "V", 1.0, 6


def parse_channel(token: str):
    token = token.strip()
    if not token:
        raise ValueError("Empty channel")
    for sep in ("-", ":", "/"):
        if sep in token:
            left, right = token.split(sep, 1)
            return (int(left.strip()), int(right.strip()))
    return int(token)


def format_channel(channel) -> str:
    pin_name = channel_name(channel)
    specimen = SPECIMEN_CHANNELS.get(channel)
    return f"{specimen} ({pin_name})" if specimen else pin_name


def main():
    try:
        recording_settings = load_recording_settings()
    except Exception as exc:
        print(f"ERROR: could not load recording settings: {exc}", file=sys.stderr)
        return 1
    parser = argparse.ArgumentParser(
        description="Serial monitor for ADC readings")
    parser.add_argument(
        "--rate", type=float, default=DEFAULT.get("sample_rate", 20), help="Target scans per second")
    parser.add_argument("--adc", choices=["auto", "ads1263", "ads1256", "mock"],
                        help="ADC backend. Auto tries ADS1263, then falls back to mock.")
    parser.add_argument("--channels",
                        help="Comma-separated inputs, for example 0-1,2-3,4-5,6-7,8-9")
    parser.add_argument("--averaging", type=int,
                        default=DEFAULT.get("averaging", 1), help="Averaging count")
    parser.add_argument("--unit", type=str, default="auto", choices=["auto", "V", "mV", "uV"],
                        help="Display unit")
    parser.add_argument("--mock", action="store_true",
                        help="Force MockAdc (same as --adc mock)")
    parser.add_argument("--gain", type=int, default=None,
                        help="PGA gain override, for example 1, 2, 4, 8, 16, 32 (ADS1256 also supports 64)")
    parser.add_argument("--auto-gain", action="store_true",
                        help="Start at minimum gain and adjust automatically; clipping is logged")
    parser.add_argument("--data-rate", type=float, default=None,
                        help="ADC conversion data rate override in SPS")
    parser.add_argument("--single-ended", type=parse_bool, default=None,
                        help="Input mode override: true for single-ended, false for differential")
    parser.add_argument("--no-chip-id-check", action="store_true",
                        help="Skip ADC chip ID validation while debugging SPI/CS wiring")
    parser.add_argument("--count", type=int, default=0,
                        help="Number of scans to read (0=run forever)")
    parser.add_argument("--log-dir", default=recording_settings["directory"],
                        help="CSV directory (default: logs); each row is flushed and fsynced")
    parser.add_argument("--max-data-lines", type=int, default=recording_settings["max_data_lines"],
                        help="Data rows per CSV file, excluding header (0=no limit)")
    parser.add_argument("--file-prefix", default=recording_settings["file_prefix"],
                        help="CSV filename prefix")
    parser.add_argument("--min-free-mb", type=int, default=recording_settings["min_free_mb"],
                        help="Pause and retry below this free space in MiB (0=no reserve)")
    parser.add_argument("--retry-seconds", type=int, default=recording_settings["retry_interval_sec"],
                        help="Seconds between storage retries (1-3600)")
    parser.add_argument("--daily-rotation", type=parse_bool, default=recording_settings["rotate_daily"],
                        help="Start a new file daily: true/false")
    parser.add_argument("--no-log", action="store_true",
                        help="Disable CSV recording")
    parser.add_argument("--quiet", action="store_true",
                        help="Print startup/errors only, suitable for unattended recording")
    args = parser.parse_args()
    if args.auto_gain and args.gain is not None:
        parser.error("choose --auto-gain or --gain")
    if not math.isfinite(args.rate) or args.rate <= 0 or args.averaging < 1 or args.count < 0:
        parser.error("rate and averaging must be positive; count must be nonnegative")
    if args.data_rate is not None and (not math.isfinite(args.data_rate) or args.data_rate <= 0):
        parser.error("ADC data rate must be finite and positive")

    adc_cfg = adc_settings("mock" if args.mock else args.adc)
    driver = adc_driver(adc_cfg["type"])
    gain_settings = dict(DEFAULT["auto_gain"])
    gain_settings["max_gain"] = min(gain_settings["max_gain"], driver.max_gain)
    if args.auto_gain:
        gain_settings["enabled"] = True
    elif args.gain is not None:
        gain_settings["enabled"] = False
    if gain_settings["enabled"]:
        adc_cfg["gain"] = gain_settings["min_gain"]
    elif args.gain is not None:
        adc_cfg["gain"] = args.gain
    if args.data_rate is not None:
        adc_cfg["data_rate"] = args.data_rate
    elif adc_cfg["type"] == "ads1256":
        adc_cfg["data_rate"] = args.rate
    if args.single_ended is not None:
        adc_cfg["single_ended"] = args.single_ended
    if args.no_chip_id_check:
        adc_cfg["validate_chip_id"] = False
    try:
        channels = ([parse_channel(x) for x in args.channels.split(",") if x.strip()]
                    if args.channels is not None else default_channels(adc_cfg["type"]))
        if not channels or len(set(channels)) != len(channels):
            raise ValueError("select at least one channel and avoid duplicate channels")
        validate_channels(channels, driver.input_count, adc_cfg["single_ended"])
        controller = AutoGain(**gain_settings)
        adc, fallback_error = create_adc(adc_cfg)
    except (ValueError, RuntimeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if adc_cfg["type"] == "mock" or fallback_error is not None:
        adc.set_sample_rate(args.rate)

    vref = float(getattr(adc, "vref", 2.5))
    gain = float(controller.gains[0] if controller.enabled else getattr(adc, "gain", 1))
    single_ended = bool(getattr(adc, "single_ended", True))
    full_scale = full_scale_voltage(adc, gain)
    unit, scale, decimals = select_unit(full_scale, args.unit)
    fs_scaled = full_scale * scale

    print(
        f"ADC: {adc.__class__.__name__} | Scan target: {args.rate:g} Hz | Channels: {', '.join(format_channel(ch) for ch in channels)}")
    if len(channels) > 1:
        print("Channels are sampled sequentially in the listed order.")
    if fallback_error is not None:
        print(f"Auto mode fallback: ADS1263 unavailable ({fallback_error})")
    if single_ended:
        range_text = f"0..{fs_scaled:.{decimals}f} {unit}"
    else:
        range_text = f"-{fs_scaled:.{decimals}f}..+{fs_scaled:.{decimals}f} {unit}"
    data_rate = getattr(adc, "data_rate", None)
    rate_text = f" | ADC data rate: {data_rate:g} SPS" if data_rate is not None else ""
    mode_text = "single-ended" if single_ended else "differential"
    print(f"Mode: {mode_text} | Gain: {gain:g} | Vref: {vref:g} V | Range: {range_text} | Unit: {unit}{rate_text}")
    if controller.enabled:
        print("Auto gain enabled; displayed range is the starting range.")
    print("Press Ctrl+C to stop.\n")

    period = 1.0 / args.rate if args.rate > 0 else 0.1
    count = 0
    first_scan = last_scan = None
    recorder = None
    recording_failed = False
    stop_requested = threading.Event()
    old_handlers = {}
    for sig in (signal.SIGINT, signal.SIGTERM):
        old_handlers[sig] = signal.signal(sig, lambda *_: stop_requested.set())
    try:
        if DEFAULT.get("log_enabled", True) and not args.no_log:
            recording_failed = True
            recorder = CsvRecorder(args.log_dir, channels, adc, args.averaging,
                                   max_data_lines=args.max_data_lines, file_prefix=args.file_prefix,
                                   rotate_daily=args.daily_rotation, min_free_mb=args.min_free_mb,
                                   included_columns=columns_for_channels(recording_settings["included_columns"], channels),
                                   retry_interval_sec=args.retry_seconds)
            recording_failed = False
            print(f"CSV directory: {recorder.directory} (flush + fsync every sample)")
        while not stop_requested.is_set():
            started = time.monotonic()
            ts = time.time()
            readings = read_scan(adc, channels, args.averaging, controller)

            if recorder is not None:
                recording_failed = True
                retry_active = False

                def retry_status(exc):
                    nonlocal retry_active
                    if exc is None:
                        print("Storage recovered; recording resumed.", file=sys.stderr)
                        retry_active = False
                    elif not retry_active:
                        controller.reset_quiet()
                        print(f"Storage unavailable; retrying every {recorder.retry_interval_sec} s: {exc}",
                              file=sys.stderr)
                        retry_active = True

                if not recorder.write_with_retry(
                        ts, readings, stop_requested, retry_status,
                        captured_monotonic=started):
                    print("Stopped during storage retry; pending sample was not saved.", file=sys.stderr)
                    recording_failed = False
                    break
                recording_failed = False
                if count == 0:
                    print(f"CSV file: {recorder.path}")

            parts = [
                f"{format_channel(ch)}: {v * scale:.{decimals}f} {unit}" for ch, v in readings.items()]
            if not args.quiet:
                print(f"{ts:.3f} | Gain x{readings.metadata['gain']} | " + " | ".join(parts)
                      + (" | CLIPPED" if readings.metadata["clipped"] else ""))

            if first_scan is None:
                first_scan = started
            last_scan = started
            count += 1
            if args.count > 0 and count >= args.count:
                break

            elapsed = time.monotonic() - started
            to_sleep = period - elapsed
            if to_sleep > 0:
                stop_requested.wait(to_sleep)
    except KeyboardInterrupt:
        print("\nStopped.")
    except Exception as exc:
        operation = "recording" if recording_failed else "read"
        print(f"\nERROR: {operation} failed; acquisition stopped: {exc}", file=sys.stderr)
        return 1
    finally:
        for sig, handler in old_handlers.items():
            signal.signal(sig, handler)
        try:
            if recorder is not None:
                recorder.close()
        finally:
            if adc is not None and hasattr(adc, "close"):
                adc.close()

    if count > 1:
        scan_rate = (count - 1) / (last_scan - first_scan)
        conversion_rate = scan_rate * len(channels) * args.averaging
        print(f"Measured: {scan_rate:.2f} scans/s | {conversion_rate:.2f} readings/s across all inputs"
              f" | {scan_rate:.2f} output samples/s per input")
    if recorder is not None:
        print(f"Saved {recorder.saved_count} samples. Last CSV: {recorder.path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
