# Setup

## Auto gain setup

GUI Gain selections persist in `gain_settings.json` across restarts/updates and
override the startup config default. Terminal flags/config are independent.

Choose **Auto** from the GUI Gain control before entering data collection mode,
or use `--auto-gain` with `serial_monitor.py`. For unattended startup, set
`DEFAULT["auto_gain"]["enabled"] = True` in `config.py`. Manual x64 remains the
default. Auto starts at x1, uses one gain for all sequential channels, reduces at
80% full scale (clipping returns to minimum), and increases after 10 seconds below
20%. Gain limits, thresholds and a 3-second increase cooldown live in that section.
Gain changes wait for ADS1256 auto-calibration and can create acquisition gaps.
Do not combine `--gain` and `--auto-gain`. ADC data rate is unchanged by Auto.

Before real use, validate safe input voltage/common-mode range, protection and
high-impedance sensor conditioning. Auto gain is not input protection. Test a
shorted differential input with proper AGND reference, known positive/negative
voltages and controlled transients, then the sequential EX1-EX3 scan. Verify CSV
gain, raw counts, conversion timestamps, clipping flags and post-change settling
against a reference instrument. Current automated validation uses MockAdc only.

The installed version appears in the Piezoelectric Monitor window title, status
bar, and Help → About Piezoelectric Monitor. Release numbers live in `VERSION`.
Git release tags use the same number with a `v` prefix.

Setup instructions for Raspberry Pi OS and development machines.

In the GUI, confirm the ADC and channel selection, then choose **Start measurement**
to begin acquisition and CSV recording.

## Install from a GitHub Release

Download and extract the ZIP for your platform from [GitHub Releases](https://github.com/wasun26/raspi-voltmeter/releases).
Use a writable folder and open a terminal there. The ZIPs include the application
and setup scripts. Windows, macOS, and desktop Linux require Python 3 with venv
support. Setup needs internet access to install dependencies.

| Platform | Set up once | Open the application |
| --- | --- | --- |
| Windows | `powershell -ExecutionPolicy Bypass -File setup.ps1` | `run_voltmeter.bat` |
| macOS | `bash setup.sh` | `bash RUN_VOLTMETER.sh` |
| Desktop Linux | `bash setup.sh` | `bash RUN_VOLTMETER.sh` |
| Raspberry Pi OS with a desktop | `bash setup.sh` | `bash RUN_VOLTMETER.sh` |

On Raspberry Pi OS, setup upgrades system packages and installs the SPI and GPIO
dependencies. Reboot if setup enables SPI or changes group permissions. Use this
platform with the ADS1256. The other platforms use MockAdc on desktop computers.
ZIP installations use manual updates. Keep existing measurement CSVs and any
`gain_settings.json` or `recording_settings.json` when switching folders.

## Build and publish release packages

For a local build, run `python scripts/build_release.py` from the repository root.
The script writes four ZIPs to `dist/` using the number in `VERSION`.
On GitHub, **Actions → Build release packages → Run workflow** builds and
checks the ZIPs and uploads them as an artifact. To publish a release, push
a `v`-prefixed tag matching `VERSION` on the commit to release. The workflow
checks the packages and attaches each ZIP separately to the GitHub Release.

## macOS

Python 3 is required. Then run:

```bash
cd /path/to/raspi-voltmeter
bash setup.sh
./RUN_VOLTMETER.sh
```

The macOS path creates `.venv`, installs `requirements.txt`, and skips the
Raspberry Pi-only GPIO/SPI setup. With `adc.type = "auto"`, it uses `MockAdc`.

## Raspberry Pi OS

### Prepare one-click updates

Install the project using `git clone` and keep its `main` branch tracking
`origin/main`. After the initial `bash setup.sh`, operators can click
**Check for updates** in the app whenever the maintainer pushes a new commit.
The Pi needs internet access for the check and for any new Python packages.
The updater does not run `sudo` or upgrade Raspberry Pi OS packages; hardware
or system package changes still require an administrator.

The in-app update stops acquisition before restarting and requires tracked code
without local edits. Operators can also close the app and double-click
`UPDATE_VOLTMETER.sh` in the project folder. Choose **Run in Terminal** if
prompted, then open `RUN_VOLTMETER.sh` after the update succeeds. The script
syncs `main` to `origin/main` and saves displaced local commits and tracked
edits for the maintainer. Saved CSV files and settings stay on the Pi.
Details and the locations of Git backups appear in `update.log`.

For the first rollout, publish the changes to `origin/main`, then give the
operator just `UPDATE_VOLTMETER.sh` from that release. Copy it into the existing
Git installation folder, beside `RUN_VOLTMETER.sh`. If needed, open its file
properties and enable execution, then double-click it. The script saves the
supplied copy under `.git` when the release adds the updater itself.

### Prerequisites

- Raspberry Pi with Raspberry Pi OS
- SPI enabled
- ADS1256 board wired to the configured GPIO pins
- Internet connection for package installation

Default ADS1256 wiring/configuration for the Raspberry Pi side:

| Signal | BCM pin |
| --- | ---: |
| DRDY | 17 |
| RESET | 18 |
| CS | 22 |
| SPI bus/device | 0 / 0 |

Default analog input wiring for the concrete resistance measurement instrument:

| Instrument output | Waveshare ADS1256 input |
| --- | --- |
| Positive mV signal | `AD0` / `AIN0` |
| Negative mV signal | `AD1` / `AIN1` |

The application reads this as differential `AD0-AD1`, with `GAIN=64` and `30 SPS`.

### Quick Setup

```bash
cd /path/to/raspi-voltmeter
bash setup.sh
sudo reboot
```

The setup script installs Python/Qt dependencies, enables SPI/I2C where possible, creates `.venv`, and installs `requirements.txt`.

After reboot:

```bash
cd /path/to/raspi-voltmeter
source .venv/bin/activate
```

Verify SPI device nodes:

```bash
ls /dev/spi*
```

Run the terminal monitor:

```bash
python serial_monitor.py --adc ads1256 --rate 30 --channels 0-1 --count 10
```

Run the GUI:

```bash
python main.py
```

## Development Machine

Windows:

```powershell
powershell -ExecutionPolicy Bypass -File setup.ps1
.venv\Scripts\activate
python serial_monitor.py --mock --rate 5 --count 5
python main.py
```

Linux/macOS:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python serial_monitor.py --mock --rate 5 --count 5
python main.py
```

## Dependencies

Portable dependencies in `requirements.txt`:

- `PyQt6`
- `pyqtgraph`
- `numpy`

Raspberry Pi OS hardware dependencies:

- `spidev`
- `RPi.GPIO` on Raspberry Pi 4 and older
- `rpi-lgpio` on Raspberry Pi 5 (it provides an `RPi.GPIO`-compatible API)

The provided `setup.sh` detects both 32-bit `arm*` and 64-bit `aarch64`, selects
the GPIO package for the detected Raspberry Pi model, and creates the virtual
environment with access to system packages. To install the GPIO package manually:

```bash
# Raspberry Pi 4 and older
sudo apt-get install python3-rpi.gpio

# Raspberry Pi 5
sudo apt-get install python3-rpi-lgpio
```

To start the GUI with the project's `.venv` automatically, double-click
`run_voltmeter.sh` in the project folder or run:

```bash
./run_voltmeter.sh
```

## Configuration

Runtime defaults are in `config.py`.

Important ADS1256 fields:

```python
"adc": {
    "type": "auto",
    "spi_bus": 0,
    "spi_device": 0,
    "drdy_pin": 17,
    "reset_pin": 18,
    "cs_pin": 22,
    "spi_hz": 20000,
    "vref": 2.5,
    "gain": 64,
    "data_rate": 30,
    "single_ended": False,
    "validate_chip_id": True,
    "expected_chip_id": 3,
}
```

Use `"type": "mock"` to force mock mode. Use `"type": "ads1256"` to require real hardware and fail if the ADS1256 cannot initialize.

You can also force real hardware from the terminal without editing `config.py`:

```bash
python serial_monitor.py --adc ads1256 --rate 30 --channels 0-1 --count 10
```

The default channel list is:

```python
"channels": [(0, 1)]
```

This enables differential `EX1` (`AD0-AD1`) at startup. In the GUI, pause,
select the desired channels under **Measurement**, choose **Apply channels**,
and start measurement. EX2 uses `AD2-AD3` and EX3 uses `AD4-AD5`.
Leave `AD6-AD7` available as a spare/reference. To enable EX1 and EX3 at
startup, set `"channels": [(0, 1), (4, 5)]` in `config.py`.

The ADS1256 reads enabled pairs sequentially. A channel change starts a new
CSV on the next reading. To verify a non-adjacent selection without hardware:

```bash
python serial_monitor.py --mock --rate 5 --channels 0-1,4-5 --count 5 --no-log
```

## Troubleshooting

### SPI device missing

```bash
sudo raspi-config
```

Enable SPI under Interface Options, reboot, then check:

```bash
ls /dev/spi*
```

### Permission denied for GPIO or SPI

Run the setup script, then reboot so group changes apply:

```bash
bash setup.sh
sudo reboot
```

### ADS1256 chip ID mismatch

Check wiring, power, SPI enablement, and the configured pins in `config.py`. The default expected chip ID is `3`, matching the Waveshare sample.

### Reading clips or stays near range limit

With `VREF=2.5V` and `GAIN=64`, the differential full-scale range is approximately:

```text
+/-78.125 mV
```

If the measured signal can exceed this range, reduce gain to `32`, `16`, or `8` in `config.py`.

### GUI display issues over SSH

Use a directly connected display or X11 forwarding. For hardware validation without a display, use:

```bash
python serial_monitor.py --rate 30 --channels 0-1 --count 10
```

### Non-Raspberry Pi testing

Use mock mode:

```bash
python serial_monitor.py --mock --rate 5 --count 5
```

## Unattended recording on Raspberry Pi OS

For an attached-display GUI deployment, use **Data collection mode** (`Ctrl+M`)
to stop graph work and refresh status every 3 seconds while CSV recording
continues. Set `collection_mode_on_start` to `True` in `config.py` to enter it at
startup. With no display, use the terminal service below to avoid GUI overhead.

Verify CSV output before installing the service:

```bash
python serial_monitor.py --adc ads1256 --channels 0-1 --rate 30 --count 10
```

CSV files are in `logs/` by default. Confirm the terminal reports `ADC: ADS1256`
and the default CSV has ten data rows in its `AD0-AD1_mV` column. If a saved
column selection is active, choose **Voltage only (mV)** in Recording settings
and remember the change to restore the default for GUI and terminal runs.

Recording defaults in `config.py` limit each CSV to 100,000 data rows and reserve
100 MiB of free drive space. Full files roll over without stopping; low space
pauses new ADC readings and retries without deleting existing data. GUI Recording settings can
remember overrides in `recording_settings.json`, which also affect terminal
startup. CLI options such as `--max-data-lines` and `--min-free-mb` override them
for a run. Check these settings before enabling the unattended service.

Edit `voltmeter.service.example`: replace `User=pi`, `WorkingDirectory`, the Python
path, and `--log-dir` with actual absolute paths. The user must have GPIO/SPI access
and write permission to the recording directory. For an external drive, configure
its mount and enable the matching `RequiresMountsFor` line so the service waits
for that drive instead of writing into an unmounted directory.

```bash
sudo cp voltmeter.service.example /etc/systemd/system/voltmeter.service
sudo systemctl daemon-reload
sudo systemctl enable --now voltmeter.service
systemctl status voltmeter.service
journalctl -u voltmeter.service -f
```

Do not run the GUI and service against the ADC simultaneously. Stop the service
with `sudo systemctl stop voltmeter.service` before manual hardware tests.
The service starts after reboot and retries failed runs every ten seconds. During
a storage outage, the running process pauses ADC reads, retries its pending sample
every five seconds by default, and resumes automatically when storage returns.
Check storage capacity for the whole deployment; an outage leaves a measurement
gap, and stopping during an outage discards the unsaved pending sample.

Before deployment, test stopping/restarting and abruptly removing power on the
actual storage setup. Previously synced rows should remain readable; an unfinished
last row may be incomplete. The local development tests do not validate Linux
directory syncing, SD-card behavior, or real power-loss recovery.
