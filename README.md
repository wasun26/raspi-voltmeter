# Piezoelectric Monitor

Raspberry Pi application for measuring voltage signals from cement-based
piezoelectric composite specimens for structural health monitoring research.
It provides live graphs, CSV recording, a terminal monitor, and a mock ADC.

## Current Hardware Target

The primary board is the [Waveshare High-Precision AD HAT (SKU 18983)](https://www.waveshare.com/product/ai/expansions/18983.htm).
The ADS1263 ADC1 driver is implemented. Raspberry Pi hardware validation is pending.

| Setting | ADS1263 default |
| --- | --- |
| SPI | Bus 0/device 0, 1 MHz, mode 1 |
| GPIO | DRDY BCM 17 with pull-up, RESET BCM 18, manual CS BCM 22 |
| ADC1 | ID 1, 32-bit signed, pulse conversions, Sinc1, 1.1 ms start delay |
| Reference and gain | Internal 2.5 V, x1 |
| ADC data rate | 400 SPS |
| Scan target | 30 complete scans/s |
| Startup channels | EX1–EX5 |

In the GUI, pause measurement and open **File → ADC settings** to choose
**ADS1256** for the older board or **ADS1263** for the five-pair HAT. Select the
ADC data rate and choose **Apply and restart**. The app remembers the rate for
each board and opens ready to measure. **Auto** tries ADS1263 and falls back to
MockAdc. **MockAdc** enables simulation directly.

The ADS1256 profile opens with EX1, x64, 30 SPS and 20 kHz SPI by default.
For terminal runs select the hardware with `--adc ads1256` or `--adc ads1263`.

## Features

- ADS1263 and legacy ADS1256 drivers using `spidev` and `RPi.GPIO`
- Mock ADC for Windows, macOS, Linux, and non-Raspberry Pi development
- Safe `auto` mode that falls back to mock ADC when hardware is unavailable
- Background acquisition manager
- PyQt6 UI with live plotting via `pyqtgraph`
- Terminal-only monitor for SSH and hardware validation

## Quick Start

Download the ZIP for your operating system from [GitHub Releases](https://github.com/wasun26/raspi-voltmeter/releases). See the [installation guide](SETUP.md#install-from-a-github-release).

### Raspberry Pi OS

```bash
cd /path/to/raspi-voltmeter
bash setup.sh
sudo reboot
```

After reboot:

```bash
source .venv/bin/activate
python serial_monitor.py --adc ads1263 --rate 5 --channels 0-1 --count 10
python main.py
```

### macOS

```bash
cd /path/to/raspi-voltmeter
bash setup.sh
./RUN_VOLTMETER.sh
```

The macOS setup skips Raspberry Pi hardware packages. With `adc.type = "auto"`,
the application uses `MockAdc` automatically.

### Development Machine

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python serial_monitor.py --mock --rate 5 --count 5
python main.py
```

On non-Raspberry Pi machines, `main.py` and `serial_monitor.py` use `MockAdc` when `config.py` has `adc.type = "auto"`.

On Windows, double-click `run_voltmeter.bat` to open the GUI using the project's
virtual environment, or run `.\.venv\Scripts\python.exe -B main.py` in PowerShell.

The GUI opens ready to measure. Choose **Start measurement** (`Ctrl+Space`) to
begin reading channels and create a CSV on the first reading. The terminal
monitor starts reading as soon as its command runs.

## Specimen channels

Pause measurement, select up to five channels in the **Measurement** panel,
choose **Apply channels**, then start measurement. Checkboxes apply to the
current app session. Set `channels` in `config.py` to change the startup selection.

| Specimen | Differential input on the Waveshare board |
| --- | --- |
| EX1 | `AD0 − AD1` |
| EX2 | `AD2 − AD3` |
| EX3 | `AD4 − AD5` |
| EX4 | `AD6 − AD7` |
| EX5 | `AD8 − AD9` |

The live readout and plot show the enabled specimens. **Voltage trend > Graph
layout** starts in **Combined** for four or five inputs. Use **Separate by
channel** for one plot per input. You can switch views during measurement.

Applying a different set starts a new CSV on the
next reading, with columns for the enabled pairs. Previous files keep their
headers and data. The default CSV uses pin-based voltage names such as `AD4-AD5_mV`.

ADS1263 ADC1 measures the selected pairs sequentially. **Scan target** is the
requested number of complete scans per second. At averaging 1, a target of 30
scans/s across five pairs calls for 150 conversions/s. The ADC's nominal 400 SPS
filter setting is separate from achieved throughput. Switching, settling, SPI,
host scheduling and recording affect throughput. The terminal reports measured
scans/s, aggregate readings/s and output samples/s per input. Detailed CSV can
store each conversion timestamp and signed raw count.

## Auto gain

Select **Auto** in the Gain control before entering data collection mode. Manual
gain starts at x1 on ADS1263. Auto starts at x1 and uses one shared gain across
the sequential channel scan. It reduces one step when any conversion reaches
80% of full scale; a clipped conversion requests the configured minimum gain.
It increases one step only after every channel stays below 20% for 10 seconds,
with a 3-second increase cooldown. Pauses/storage retries reset quiet-time credit.
These thresholds and gain limits are configurable in `config.py` under
`auto_gain`; set `enabled=True` there to start unattended sessions in Auto.
GUI selections are remembered in `gain_settings.json` and restored after restart,
including an app update. A saved x64 preference uses the configured ADS1263 gain at startup.
The terminal uses its explicit flags/config rather than the GUI preference file.

Gain changes are applied between scans. The ADS1263 verifies the PGA register
and supports x1 to x32. The nominal differential range is ±2.5 V at x1 and
±78.125 mV at x32. Each pin must also satisfy the common-mode and analog supply
limits. Review peak voltage, source impedance, protection and bias/return
before connecting a specimen. [TI ADS1263 datasheet](https://www.ti.com/lit/ds/symlink/ads1263.pdf)

Detailed CSV capture metadata records actual gain, mode, change reason/duration, ADC data
rate, peak fraction and clipping. Per-channel fields record conversion timestamps
and raw counts, including JSON arrays containing every conversion when averaging.
`raw_count` is the last conversion; `raw_min`/`raw_max` span the averaging group.
Auto includes these metadata columns when a detailed CSV selection is in use.
Voltage-only CSVs keep their voltage columns in Auto. Schema changes start a
new file. Mock raw counts are simulated. UI reports current
gain and cumulative clipped scans even when the graph is disabled.

Terminal use: `python serial_monitor.py --mock --auto-gain --rate 5 --channels 0-1,2-3,4-5,6-7,8-9 --count 5`.
Auto gain is implemented and mock-tested; settling, calibration gaps and signal
accuracy on Raspberry Pi/ADS1263 remain to be hardware-validated.

## Update from the app

The software version is shown in the window title, status bar, and **Help → About Piezoelectric Monitor**.
`VERSION` is the single source of the release number. For each release, bump it
using `MAJOR.MINOR.PATCH`, commit the change, and tag that commit `vMAJOR.MINOR.PATCH`
(for example, `v0.1.0`). Push both the commit and tag to publish a release. The
update checker still detects new commits when their version number is unchanged;
the dialog shows both the version and short commit ID.

An installed Git checkout on the `main` branch can update itself after the
maintainer pushes new code to `origin/main`. Click **Check for updates** in the
toolbar or Help menu. Checking does not interrupt measurement. If a version is
available, click **Update and restart**. The app stops acquisition, closes the
current CSV, updates code with a fast-forward merge, installs changed Python
requirements if needed, and reopens. Choose **Start measurement** to begin a new
CSV session after the update.

The update preserves CSV recordings in `logs/` or a custom recording folder,
saved recording and gain settings, and other untracked or ignored files.
If incoming code would overwrite a local file or replace a local directory,
the update stops. It refuses to overwrite locally edited tracked code (including
`config.py`) or to merge diverged Git history; ask the maintainer to handle
those cases. Use a Git clone rather than a downloaded ZIP, and keep the Pi
connected to the internet for update checks. If an update fails before code is
changed, the app resumes the prior recording setup in a new CSV file.

This update path has been tested with mock data and a local Git remote. It has
not yet been validated on Raspberry Pi hardware.

### Update from the Raspberry Pi file manager

`RUN_VOLTMETER.sh` checks `origin/main` before each launch. When new code is
available, the app opens the **Check for updates** dialog. Choose **Update and
restart** to install it or **Close** to continue using the installed version.
The check also catches new commits with the same release number. The app still
opens if the check fails or the Pi is offline. An available update or a check
failure is logged in `launcher.log`.

Close Piezoelectric Monitor, then double-click `UPDATE_VOLTMETER.sh` in the
project folder. If prompted, choose **Run in Terminal** to see the result.
After a successful update, open `RUN_VOLTMETER.sh` as usual.
For a first rollout to an older Git installation, copy the published
`UPDATE_VOLTMETER.sh` into the project folder and run it the same way.

The script syncs the installed checkout's `main` branch to `origin/main`, even
if the two histories differ. It saves local commits that would lose their
branch reference under `backup/voltmeter-*`, and saves staged and unstaged code
edits in `git stash` for the maintainer to recover. Those saved edits are kept
separately from the updated code. CSV recordings, saved settings, and other
untracked or ignored files stay in place. If a path collision could overwrite a
local file, the update stops and records details in `update.log`.

The script updates code only. Use the in-app updater for an update that also
installs changed Python requirements.

## Useful Commands

Run terminal monitor with mock ADC:

```bash
python serial_monitor.py --mock --rate 5 --count 5
```

Run terminal monitor against ADS1263 and fail clearly if hardware cannot initialize:

```bash
python serial_monitor.py --adc ads1263 --rate 5 --channels 0-1 --count 10
```

Run terminal monitor against ADS1263 or fallback mock in `auto` mode:

```bash
python serial_monitor.py --rate 30 --channels 0-1 --count 10
```

Run the GUI:

```bash
python main.py
```

## Continuous CSV Recording

Recording is enabled by default in both the GUI and terminal monitor via
`log_enabled` and `log_dir` in `config.py`. Each acquired reading (or averaged
reading when averaging is enabled) is written before it is displayed. Each write
uses `flush()` and `os.fsync()` before being counted as saved. No in-memory queue
builds up: slow storage reduces the effective acquisition rate. This records
software readings, not every ADC conversion at the configured hardware SPS.

CSV files use date/time and sequential file numbers, rotate on the local calendar
day by default, and preserve existing files. By default, each row contains only
the enabled channels’ measured voltage in mV. For EX1 and EX3 the columns are
`AD0-AD1_mV` and `AD4-AD5_mV`.

To replace a remembered column selection, pause and choose **Voltage only (mV)**
in **Recording settings > CSV columns**. The same panel supports optional
columns such as timestamp, ADC source, gain, and conversion metadata. At least
one voltage column is required. Applying the setting starts a new CSV on the
next reading.

Test recording without hardware:

```bash
python serial_monitor.py --mock --rate 5 --count 5
```

Run unattended on Raspberry Pi with real hardware (Ctrl+C stops after the pending
write finishes; omit `--count` to run indefinitely):

```bash
python serial_monitor.py --adc ads1263 --channels 0-1,2-3,4-5,6-7,8-9 --rate 30 --quiet --log-dir /path/to/data
```

Use `--adc ads1256` at the test site so missing hardware fails instead of recording
mock measurements. `auto` retains its mock fallback. The terminal and GUI show
the active ADC, and detailed CSVs can include `adc_source`.
`--no-log` disables terminal recording; `--log-dir` selects its destination.
The GUI shows the CSV path and number of successfully synced samples. On a storage
write, sync, or low-space error, acquisition holds its current sample and retries
at the configured interval without growing a queue. The terminal logs the outage
and recovery even with `--quiet`. New ADC readings pause until that sample is saved;
an outage therefore leaves a time gap in the measurements. When storage returns,
the retry uses a new CSV file and acquisition resumes automatically. If a sync
failed after a row reached the drive, the old file may contain an unconfirmed copy
of that row. The optional timestamp and sequence columns can identify the
duplicate. Non-storage errors still stop acquisition.

The GUI's **Save data — CSV** panel shows saving/paused/error status, saved sample
count, last saved time, recording folder, and current file. **Open folder** and
**Copy file path** help inspect the CSV. **Pause measurement** stops both reading
and saving; **Start measurement** resumes into the same session. To select a new
destination, pause first and use **Change folder…**; this starts a new CSV session
with its own saved count and keeps old files. Folder selection applies to the
current run; set `log_dir` in `config.py` to change the startup destination.
The chart uses mV, and mock measurements are labeled
**SIMULATED DATA**.

The menu bar provides **File** (open/change recording folder, copy path, exit),
**View** (panels, reset layout, clear graph with `Ctrl+R`, full screen with
`F11`/`Esc`), and **Help** (recording guide with `F1`, about). Start/pause remains
available through the Measurement panel button or `Ctrl+Space`.
The Measurement, Save data, and Voltage trend panels are movable `QDockWidget`
panels: drag their titles to rearrange, resize using dividers, dock at any edge,
or stack them as tabs. Double-click a title to float/dock its panel. Closing a
panel hides it without stopping acquisition or saving; reopen it through View.
**View > Reset panel layout** restores the original arrangement.
Clearing the graph does not change CSV files or saved counts.
Folder changes stay unavailable while measuring. The Save data panel stays visible
and reports automatic retries during a storage outage.

### Recording settings

Pause measurement, then choose **File > Recording settings…** (`Ctrl+,`) or the
**Settings…** button in Save data. Applying settings starts a new session, resets
that session's counters, and keeps all old files.

| Setting | Default | Behavior |
| --- | --- | --- |
| Save folder | `logs` | Choose a local or mounted drive directory. |
| File name prefix | `voltmeter` | Letters/numbers/underscore/hyphen; date, time and sequential file number are added. |
| Max data lines / file | `100000` | Excludes the CSV header. Rotate before the next row once full; `0` disables this limit. |
| Daily rotation | On | Rotate on the local calendar day, independently of the row limit. |
| CSV columns | Voltage only (mV) | Save each enabled pair in millivolts. Detailed fields are available in settings. |
| Minimum free drive space | `100` MiB | Check before the first write and every 5 seconds; pause acquisition and retry below the threshold. `0` disables the reserve. Never delete old files. |
| Storage retry interval | `5` s | Retry the pending sample without taking new readings until it is saved. |
| Remember settings | On | Store preferences in `recording_settings.json` in the project folder for GUI and terminal startup. |

Defaults remain in `config.py`; remembered preferences override them. Unticking
Remember applies settings to this session only and leaves previously remembered
preferences unchanged. Preference write errors prevent applying the new session.
The file-row count, files created, current file size and latest free-space reading
are shown in Save data. Syncing every reading remains mandatory; there is no
automatic retention/deletion or downsampling of saved readings.

Terminal overrides are available without changing remembered preferences:

```bash
python serial_monitor.py --mock --count 5 --max-data-lines 2 --file-prefix site_test --min-free-mb 100 --retry-seconds 5
```

This produces three CSV files with 2, 2 and 1 data rows. A daily and a line-count
boundary at the same time produces one new file. A malformed preferences file
causes a startup error; fix it or rename it to use config defaults.

New filenames look like `voltmeter_20261011_143000_0001.csv`; no random identifier
is added. If a name already exists (including a restart within the same second),
the file number advances until an unused name can be created exclusively.
Rotation happens before writing the next data row after a full file, so stopping
exactly at the limit does not create an empty trailing file. UI numbers use
Western Arabic digits `0–9` regardless of the system locale.
Numeric input fields show commas as thousands separators (for example `100,000`).
Units such as Hz, rows and MiB appear next to the field, outside the editable text.

### Data collection mode

Use the **Data collection mode** toolbar button, **File > Data collection mode**,
or `Ctrl+M` for unattended GUI recording. The Measurement and Voltage trend panels
are hidden; Save data keeps the saved count, latest time, file and disk status.
The toolbar still provides start/pause, and the status bar identifies real/mock
ADC data. UI refresh slows from 100 ms to 3 seconds. Graph buffers are cleared,
no new plot points are prepared, and graph downsampling/redrawing stops.
The ADC rate, gain, CSV sequence, rotation and flush/fsync policy stay unchanged.
The first ADC or storage error wakes the UI immediately; storage recovery also
refreshes the status immediately.

**Return to live view** restores the previous panel arrangement and starts fresh
display history; data recorded during collection mode stays in CSV. A closed,
inactive-tab or minimized graph also stops buffering/drawing, and resumes with
fresh history when visible. Unchanged graph data is not redrawn on every timer
tick. Reset panel layout restores panel positions while preserving the current
mode; in collection mode only Save data remains visible.

For GUI startup in this mode, set `collection_mode_on_start = True` in `config.py`.
`collection_ui_refresh_ms` sets its status interval (default 3000 ms, minimum
1000 ms). Mode controls are unavailable when CSV recording is disabled.
This reduces GUI work; power and temperature savings require measurement on the
actual Pi. It does not turn off the display or desktop automatically. For a site
without a display, the terminal `--quiet` service avoids creating the GUI entirely.

Successfully synced data relies on the storage device honoring sync requests.
Power loss during an unfinished write can leave an incomplete last row; discard
that row when analyzing. A restart writes a new file and preserves old files.
An unavailable drive cannot retain readings acquired while it is offline; the
program pauses acquisition and holds one pending sample in memory until storage
recovers. Pausing and resuming the GUI keeps that sample; closing the program or
stopping the terminal process during an outage discards it.
This does not protect against permanent drive failure. Validate actual power-cut recovery
on the intended Pi/drive before a month-long test, and provide enough free space
and a separate backup if required. At 30 rows/s and 200 bytes/row, budget roughly
15.6 GB per 30 days; actual size and rate depend on the data and storage.

For startup after a reboot, see `voltmeter.service.example` and SETUP.md.

## Project Layout

```text
raspi-voltmeter/
|-- main.py                 # PyQt6 GUI entry point
|-- serial_monitor.py       # Terminal monitor entry point
|-- config.py               # Runtime configuration
|-- requirements.txt        # Cross-platform Python dependencies
|-- setup.sh                # Raspberry Pi OS setup helper
|-- setup.ps1               # Windows development setup helper
|-- hardware/
|   |-- adc.py              # MockAdc and legacy ADS1256 driver
|   |-- ads1263.py          # ADS1263 ADC1 driver
|   `-- factory.py          # Backend selection
|-- core/
|   `-- acquisition.py      # Background acquisition manager
|-- gui/
|   |-- main_window.py      # Main PyQt6 window
|   `-- chart.py            # Plotting helpers
`-- Wasveshare - Sample/    # Vendor samples used as ADS1256 reference
```

## Notes

- `requirements.txt` intentionally contains portable GUI/data packages only.
- On Raspberry Pi OS, use the provided `setup.sh`; it installs `spidev` plus
  `RPi.GPIO` on Pi 4 and older or the compatible `rpi-lgpio` backend on Pi 5.
- Double-click `run_voltmeter.sh` in the project folder to start `main.py` with
  `.venv/bin/python`; manual virtualenv activation is not needed.
- Hardware acquisition requires real Raspberry Pi GPIO/SPI access.
- ADS1263 ADC1 voltage in V is `signed_count * VREF / (2**31 * gain)`.
- Keep hardware-specific changes inside `hardware/`.

## Wiring For mV Differential Measurement

Use the [Setup guide](SETUP.md) for the pinout and bench checks. For each pair,
route the conditioned positive and negative outputs to the specified AIN
terminals on the HAT. Confirm the reference/bias return and common-mode voltage
of each input. [Waveshare pinout](https://www.waveshare.com/wiki/High-Precision_AD_HAT)
