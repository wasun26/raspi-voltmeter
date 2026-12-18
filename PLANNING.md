# Planning

Auto gain: implemented for GUI and terminal, with shared sequential-scan gain,
x1 startup, 80% reduction threshold, 20%/10-second quiet increase criterion and
3-second increase cooldown. GUI gain-mode choices persist across restarts/updates
and override config. Manual x1 is the ADS1263 default. Acquisition owns gain
changes and verifies the ADS1263 PGA register before the next conversion.
Acquisition retains capture-time gain, per-conversion raw counts and timestamps,
clipping and gain-change metadata across storage retries. Detailed CSVs can
store those fields. Voltage-only CSVs store the enabled pairs in mV.
Mock and driver-call tests cover bipolar clipping, averaging, channel peaks,
hysteresis and metadata preservation. Real hardware settling, timing gaps,
source-loading effects at different gains and transient accuracy remain planned
validation. Input protection/bias and common-mode review remain prerequisites.

The desktop application is named **Piezoelectric Monitor**. Its version comes
from `VERSION`, and release tags use a `v` prefix. The update dialog displays
release numbers and commit IDs and follows new commits on `origin/main`.
Raspberry Pi update behavior remains to be hardware-validated.

## Project

**การพัฒนาต้นแบบและการวัดสัญญาณของวัสดุผสมเพียโซอิเล็กทริกที่มีซีเมนต์เป็นฐานสำหรับการใช้เซ็นเซอร์ในการตรวจสอบสภาพโครงสร้าง**

Working English title: **Prototype Development and Signal Measurement of Cement-Based Piezoelectric Composites for Structural Health Monitoring Sensor Applications**.

## Objective

Develop a Raspberry Pi-based prototype that safely acquires, displays, and records electrical signals from up to five cement-based piezoelectric composite specimens under controlled concrete loading. Preserve raw voltage and support traceable calibration to engineering quantities when experimental calibration becomes available.

## Architecture and Channel Plan

```text
Applied load / structural event
  -> cement-based piezoelectric specimens EX1–EX5
  -> protection and signal conditioning
  -> ADS1263 ADC1 differential multiplexer
  -> Raspberry Pi 5
  -> timestamp, visualization, and research log
  -> optional calibrated engineering value
```

| Specimen | ADS1263 pair | Acquisition |
| --- | --- | --- |
| EX1 | AIN0-AIN1 | Differential |
| EX2 | AIN2-AIN3 | Differential |
| EX3 | AIN4-AIN5 | Differential |
| EX4 | AIN6-AIN7 | Differential |
| EX5 | AIN8-AIN9 | Differential |

ADC1 measures each pair sequentially. The initial profile uses the internal
2.5 V reference, x1 gain, Sinc1, pulse conversion with a 1.1 ms start delay
and a nominal ADC rate of 400 SPS. The 30 scans/s target calls for 150
conversions/s at averaging 1. Measure achieved throughput and timing skew on the
Pi. [TI ADS1263 datasheet](https://www.ti.com/lit/ds/symlink/ads1263.pdf)

## Current Baseline

- One-click Git update check and fast-forward installation are implemented in
  the GUI. Local Git and mock tests pass; Raspberry Pi hardware validation is
  still pending. The update stops acquisition and leaves a measurement gap.
- ADS1263 (Waveshare SKU 18983) is implemented with SPI0 at 1 MHz, mode 1,
  manual BCM 22 CS, BCM 17 DRDY and BCM 18 RESET. Explicit ADS1256 support is
  available. [Waveshare pinout](https://www.waveshare.com/wiki/High-Precision_AD_HAT)
- Raspberry Pi 5 uses `rpi-lgpio`; Pi 4 retains `RPi.GPIO`; macOS uses `MockAdc` in auto mode.
- ADS1263 starts with all five differential pairs enabled.
- Implemented GUI selection for ADS1256 or ADS1263 and per-board ADC data rates.
  The app applies those settings on restart and leaves measurement paused.
- The GUI waits for **Start measurement** before acquisition and CSV recording.
- The GUI can enable any nonempty subset of EX1–EX5 while paused. Acquisition,
  readout and plots use those fixed pairs in pin order. A channel change starts
  a new CSV session with the selected pairs.
- The terminal accepts explicit differential pairs, including non-adjacent pairs.
- Five-pair acquisition is implemented and tested with MockAdc. Real scan
  timing, settling and analog conditioning remain to be hardware-validated.

## Questions to Resolve

1. Expected typical and worst-case bipolar voltage for each specimen.
2. Test type: quasi-static, cyclic, impact, cracking, or a combination.
3. Required event duration and frequency bandwidth.
4. Specimen source impedance and charge sensitivity.
5. Need for a voltage buffer or charge amplifier.
6. Required protection, bias return, shielding, cabling, and grounding.
7. Desired calibrated output: voltage, charge, force, stress, strain, or health indicator.
8. Whether true simultaneous EX1–EX5 sampling is mandatory; if so, evaluate a simultaneous-sampling ADC.

## Roadmap

### Phase 1 — Characterize and protect the input

- Record specimen construction, dimensions, electrodes, polarization, cable, and connector.
- Measure impedance and signal amplitude under controlled load with laboratory equipment.
- Define safe ADC limits and design protection/signal conditioning.
- Decide between direct voltage acquisition, buffering, and charge amplification.

Exit: reviewed schematic, expected voltage range, selected gain/rate, and safe connection procedure.

### Phase 2 — Acquire EX1–EX5

- Implemented EX1–EX5 selection using fixed pairs 0-1, 2-3, 4-5, 6-7, and 8-9.
- Implemented a sequential scan and per-conversion timestamps.
- Validate multiplexer settling and discard/delay the first post-switch conversion if required.
- Compare terminal throughput with the detailed CSV's per-conversion timestamps.
- MockAdc keeps independent samples and raw counts for each channel.

Exit: stable five-pair terminal acquisition with verified timing and labels.

### Phase 3 — Research logging

- Define versioned CSV fields: timestamp, elapsed time, specimen, pair, raw count, raw voltage, gain, rate, and flags.
- Record test ID, batch, load protocol, operator, calibration ID, and notes.
- Use safe filenames and flushing; record dropped samples, clipping, errors, and mock fallback.

Exit: a saved experiment is interpretable without undocumented UI state.

### Phase 4 — Calibration and processing

- Add per-specimen baseline capture while retaining raw voltage.
- Add versioned calibration profiles with coefficients, units, range, and provenance.
- Add only filters justified by measured bandwidth.
- Detect clipping, disconnection, abnormal noise, and out-of-calibration values.
- Compare derived output against a traceable reference load instrument.

Exit: calibrated output has documented error/uncertainty and is reproducible from raw logs.

### Phase 5 — EX1–EX5 GUI

- Implemented separate raw-voltage graphs by default, with a combined view for
  overlaying the enabled channels.
- Show backend, saturation, effective rate, logging state, and calibration state.
- Add start/stop experiment and deliberate zero/baseline controls.
- Permit raw and calibrated views without discarding raw data.

Exit: an operator can run a five-specimen test without confusing voltage with strain/force.

### Phase 6 — Validate the system

- Test shorted-input noise and each pair with a known safe voltage.
- Quantify settling and crosstalk during scanning.
- Compare against a reference oscilloscope or DAQ.
- Test repeatability, drift, clipping, recovery, cyclic load, and long logging.
- Document Raspberry Pi 5 wiring, operation, shutdown, recovery, and export.

Exit: repeatable end-to-end results and documented limitations for the project report.

## Immediate Next Actions

1. Characterize one specimen and its conditioning before connecting it to ADS1263.
2. Confirm slow-load versus fast-transient requirements.
3. Select and review the protection/conditioning circuit.
4. Validate AIN0-AIN1 using a known safe source on Raspberry Pi 5.
5. Verify EX1–EX5 polarity and conversion timestamps on Raspberry Pi.
6. Measure real five-pair scan rate and settling.

## Main Risks

- Unexpected piezoelectric transients may damage or clip the ADC.
- High source impedance may cause signal loading and slow multiplexer settling.
- The effective per-pair rate may miss impact or fracture events.
- One timestamp per whole scan would hide EX1–EX5 timing offsets.
- Raw voltage could be scientifically mislabeled as force, stress, or strain.
- Long embedded-sensor cables may introduce noise and grounding problems.

## Out of Scope Until Characterized

Durable CSV recording now runs in the acquisition path and terminal monitor:
flush/fsync per reading, daily/session file separation, measured voltage in mV by
default, optional ADC source and capture metadata, and graceful shutdown before
file closure.
`voltmeter.service.example` provides opt-in unattended startup on Raspberry Pi OS.
Mock tests cover rotation, session preservation, sync failures, and shutdown.
Real hardware, month-long operation, and abrupt power-loss testing remain site
validation tasks.

- Validate with the Waveshare ADS1263 HAT.
- Add calibration support.
- Add lightweight tests for mock ADC and config-driven ADC creation.
- Update setup scripts if they still reference removed test/demo paths.
- Simultaneous sampling across all five pairs.
- Converting voltage to engineering quantities without calibration data.
- Direct impact/fracture connection without protection review.
- Treating mock output as evidence of hardware accuracy.
