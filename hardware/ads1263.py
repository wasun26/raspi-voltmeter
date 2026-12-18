"""ADS1263 ADC1 driver for the Waveshare High-Precision AD HAT."""
import math
import time

from hardware.adc import AdcDevice, full_scale_voltage, validate_channels


class ADS1263(AdcDevice):
    """Start one ADC1 conversion after selecting each input pair."""

    max_gain = 32
    max_code = 0x7FFFFFFF
    differential_scale = 1
    DATA_RATES = (2.5, 5, 10, 16.6, 20, 50, 60, 100, 400, 1200, 2400, 4800,
                  7200, 14400, 19200, 38400)

    REG_ID = 0x00
    REG_POWER = 0x01
    REG_INTERFACE = 0x02
    REG_MODE0 = 0x03
    REG_MODE1 = 0x04
    REG_MODE2 = 0x05
    REG_INPMUX = 0x06
    REG_REFMUX = 0x0F

    CMD_START1 = 0x08
    CMD_STOP1 = 0x0A
    CMD_RDATA1 = 0x12
    CMD_RREG = 0x20
    CMD_WREG = 0x40

    def __init__(self, spi_bus=0, spi_device=0, drdy_pin=17, reset_pin=18, cs_pin=22,
                 vref=2.5, gain=1, data_rate=400, single_ended=False, spi_hz=1_000_000,
                 validate_chip_id=True, expected_chip_id=1):
        import spidev
        import RPi.GPIO as GPIO

        self.GPIO = GPIO
        self.vref = float(vref)
        if not math.isfinite(self.vref) or self.vref <= 0:
            raise ValueError("Reference voltage must be finite and positive")
        self.single_ended = bool(single_ended)
        self.cs_pin = cs_pin
        self.drdy_pin = drdy_pin
        self._pins = []
        self.spi = spidev.SpiDev(spi_bus, spi_device)
        try:
            self.spi.max_speed_hz = spi_hz
            self.spi.mode = 0b01
            GPIO.setmode(GPIO.BCM)
            GPIO.setup(self.cs_pin, GPIO.OUT, initial=GPIO.HIGH)
            self._pins.append(self.cs_pin)
            GPIO.setup(self.drdy_pin, GPIO.IN, pull_up_down=GPIO.PUD_UP)
            self._pins.append(self.drdy_pin)
            GPIO.setup(reset_pin, GPIO.OUT, initial=GPIO.LOW)
            self._pins.append(reset_pin)
            time.sleep(0.01)
            GPIO.output(reset_pin, GPIO.HIGH)
            time.sleep(0.05)
            if validate_chip_id:
                chip_id = self._read_reg(self.REG_ID) >> 5
                if chip_id != expected_chip_id:
                    raise RuntimeError(
                        f"ADS1263 chip ID mismatch: expected {expected_chip_id}, got {chip_id}"
                    )
            self._transfer([self.CMD_STOP1])
            self._configure_reg(self.REG_POWER, 0x01)  # Internal 2.5 V reference.
            self._configure_reg(self.REG_REFMUX, 0x00)
            self._configure_reg(self.REG_INTERFACE, 0x05)  # Status and checksum.
            self._configure_reg(self.REG_MODE0, 0x48)  # Pulse mode, 1.1 ms delay.
            self._configure_reg(self.REG_MODE1, 0x00)  # Sinc1.
            self._configure_mode(gain, data_rate)
        except Exception:
            self.close()
            raise

    def _transfer(self, data):
        self.GPIO.output(self.cs_pin, self.GPIO.LOW)
        try:
            return self.spi.xfer2(data)
        finally:
            self.GPIO.output(self.cs_pin, self.GPIO.HIGH)

    def _read_reg(self, register):
        return self._transfer([self.CMD_RREG | register, 0, 0])[-1]

    def _configure_reg(self, register, value):
        self._transfer([self.CMD_WREG | register, 0, value])
        if self._read_reg(register) != value:
            raise IOError(f"ADS1263 register 0x{register:02X} verification failed")

    def _configure_mode(self, gain, rate):
        if gain not in (1, 2, 4, 8, 16, 32):
            raise ValueError(f"Unsupported ADS1263 gain: {gain}")
        if not math.isfinite(rate) or rate <= 0:
            raise ValueError("ADC data rate must be finite and positive")
        selected_rate = min(self.DATA_RATES, key=lambda sps: abs(sps - rate))
        gain_code = int(gain).bit_length() - 1
        self._configure_reg(self.REG_MODE2, (gain_code << 4) | self.DATA_RATES.index(selected_rate))
        self.gain = int(gain)
        self.data_rate = selected_rate

    def set_gain(self, gain):
        if gain != self.gain:
            self._configure_mode(gain, self.data_rate)

    def read_voltage(self, channel=0):
        validate_channels((channel,), self.input_count, self.single_ended)
        positive, negative = channel if isinstance(channel, (tuple, list)) else (channel, 10)
        mux = (positive << 4) | negative  # 10 selects AINCOM.
        self._transfer([self.CMD_WREG | self.REG_INPMUX, 0, mux])
        self._transfer([self.CMD_START1])
        # START deasserts DRDY before the programmed 1.1 ms conversion delay.
        time.sleep(0.00005)
        deadline = time.monotonic() + 1.0
        while self.GPIO.input(self.drdy_pin):
            if time.monotonic() >= deadline:
                self._transfer([self.CMD_STOP1])
                raise TimeoutError("ADS1263 DRDY timeout")
            time.sleep(0.0001)
        captured_at = time.time()
        _, status, *data, checksum = self._transfer([self.CMD_RDATA1, 0, 0, 0, 0, 0, 0])
        if ((sum(data) + 0x9B) & 0xFF) != checksum:
            raise IOError("ADS1263 ADC1 checksum mismatch")
        if not status & 0x40 or status & 0x11:
            raise IOError(f"ADS1263 invalid ADC1 status 0x{status:02X}")
        self.last_conversion_unix_s = captured_at
        self.last_overrange = bool(status & 0x0E)
        self.last_raw = int.from_bytes(bytes(data), "big", signed=True)
        return self.last_raw * full_scale_voltage(self) / (1 << 31)

    def close(self):
        try:
            self.spi.close()
        finally:
            if self._pins:
                self.GPIO.cleanup(self._pins)
