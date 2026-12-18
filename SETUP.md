# Setup

## Auto gain setup

GUI Gain selections persist in `gain_settings.json` across restarts/updates and
override the startup config default. Terminal flags/config are independent.

Choose **Auto** from the GUI Gain control before entering data collection mode,
or use `--auto-gain` with `serial_monitor.py`. For unattended startup, set
`DEFAULT["auto_gain"]["enabled"] = True` in `config.py`. Manual x1 is the ADS1263
default. Auto starts at x1, uses one gain for all sequential channels, reduces at
80% full scale (clipping returns to minimum), and increases after 10 seconds below
20%. Gain limits, thresholds and a 3-second increase cooldown live in that section.
The ADS1263 verifies gain changes before the next scan.
Do not combine `--gain` and `--auto-gain`. ADC data rate is unchanged by Auto.

Before real use, validate safe input voltage/common-mode range, protection and
high-impedance sensor conditioning. Auto gain is not input protection. Test a
shorted differential input with proper AGND reference, known positive/negative
voltages and controlled transients, then the sequential EX1–EX5 scan. Verify CSV
gain, raw counts, conversion timestamps, clipping flags and post-change settling
against a reference instrument. Raspberry Pi hardware validation is pending.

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
platform with the ADS1263 HAT. The other platforms use MockAdc on desktop computers.
ZIP installations use manual updates. Keep existing measurement CSVs and any
`gain_settings.json`, `recording_settings.json` or `adc_settings.json` when switching folders.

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
- Waveshare High-Precision AD HAT (SKU 18983) mounted on the 40-pin header
- Internet connection for package installation

The ADS1263 HAT uses SPI mode 1 at 1 MHz and these Raspberry Pi signals.

| Signal | BCM pin |
| --- | ---: |
| DRDY | 17 |
| RESET | 18 |
| CS | 22 |
| SPI bus/device | 0 / 0 |

| Specimen | Positive | Negative |
| --- | --- | --- |
| EX1 | AIN0 | AIN1 |
| EX2 | AIN2 | AIN3 |
| EX3 | AIN4 | AIN5 |
| EX4 | AIN6 | AIN7 |
| EX5 | AIN8 | AIN9 |

Before connecting a specimen, characterize its voltage and impedance and review
input protection, a bias/return path and the common-mode limits. Use a known
safe source with a defined common mode to validate EX1 first. [Waveshare pinout](https://www.waveshare.com/wiki/High-Precision_AD_HAT)
[TI ADS1263 datasheet](https://www.ti.com/lit/ds/symlink/ads1263.pdf)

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
python serial_monitor.py --adc ads1263 --rate 5 --channels 0-1 --count 10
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

In the GUI, pause measurement, then open **File → ADC settings**. Select the
board and its ADC data rate, then choose **Apply and restart**. The app remembers
each board's selected rate in `adc_settings.json`. Gain and scan target are in
the **Measurement** panel. An unavailable explicitly selected board leaves
the ADC settings menu available and disables measurement until the next
successful restart. Power down the Raspberry Pi before swapping HATs.

For the terminal, pass `--adc` or set `DEFAULT["adc"]["type"]` in `config.py`.
Use `auto` to try ADS1263 and fall
back to mock, `ads1263` or `ads1256` to require the respective hardware, or
`mock` to simulate the new board. `ADC_PROFILES` contains model-specific defaults.

For ADS1263, the ADC1 defaults are x1, an internal 2.5 V reference, Sinc1,
a 1.1 ms preconversion delay and 400 SPS. In the terminal, `--data-rate` sets
the ADC conversion rate, rounded to a supported setting. `--rate` sets the
target complete scans/s. With the explicit legacy ADS1256 backend, the scan
target also supplies the ADC rate if `--data-rate` is omitted. The terminal
reports measured throughput after a run.

The default channel list selects EX1–EX5 for ADS1263 and EX1 for ADS1256.
For a smaller startup set, set `DEFAULT["channels"]` to a list of pairs, for
example `[(0, 1), (4, 5)]`. In the GUI, pause, choose pairs under **Measurement**,
then **Apply channels**. A channel change starts a new CSV at the next reading.

Check a single pair, then validate all five with known signals before connecting
specimens. In Recording settings, enable detailed metadata to save conversion
timestamps and signed counts for each pair.

```bash
python serial_monitor.py --adc ads1263 --rate 5 --channels 0-1 --count 10
python serial_monitor.py --adc ads1263 --rate 5 --channels 0-1,2-3,4-5,6-7,8-9 --count 20
python serial_monitor.py --mock --rate 5 --count 5 --no-log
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

### ADC chip ID mismatch

Check power, SPI enablement, GPIO mapping and board type. The expected chip IDs
are 1 for ADS1263 and 3 for ADS1256.

### Reading clips or stays near range limit

The ADS1263 nominal differential range is ±2.5 V divided by gain. Check each
input's common mode and the differential level against the datasheet. At gains
above x1, reduce gain if the signal clips. [TI ADS1263 datasheet](https://www.ti.com/lit/ds/symlink/ads1263.pdf)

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
python serial_monitor.py --adc ads1263 --channels 0-1,2-3,4-5,6-7,8-9 --rate 30 --count 10
```

CSV files are in `logs/` by default. Confirm the terminal reports `ADC: ADS1263`
and the default CSV has ten data rows and five voltage columns. If a saved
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
