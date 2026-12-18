"""Check ADS1263 ADC1 transactions and five-pair capture without a Raspberry Pi."""
import json
import sys
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from core.auto_gain import AutoGain, read_scan
from hardware.ads1263 import ADS1263


class ADS1263Tests(unittest.TestCase):
    def setUp(self):
        self.registers = {0: 0x20}
        self.mux_order = []
        self.codes = dict(zip((0x01, 0x23, 0x45, 0x67, 0x89),
                              (0, 0x40000000, -0x40000000, 0x7FFFFFFF, -0x80000000)))
        self.status = 0x40
        self.bad_checksum = False
        self.spi = Mock()
        self.spi.xfer2.side_effect = self.transfer
        self.gpio = Mock(LOW=0, HIGH=1)
        self.gpio.input.return_value = 0
        pi_module = ModuleType("RPi")
        pi_module.GPIO = self.gpio
        modules = {"RPi": pi_module, "RPi.GPIO": self.gpio,
                   "spidev": SimpleNamespace(SpiDev=Mock(return_value=self.spi))}
        with patch.dict(sys.modules, modules), patch("hardware.ads1263.time.sleep"):
            self.adc = ADS1263()
        self.addCleanup(self.adc.close)

    def transfer(self, frame):
        command = frame[0]
        if command & 0xE0 == 0x40:
            self.registers[command & 0x1F] = frame[2]
        elif command & 0xE0 == 0x20:
            return [0, 0, self.registers[command & 0x1F]]
        elif command == 0x08:
            self.mux_order.append(self.registers[0x06])
        elif command == 0x12:
            code = self.codes[self.mux_order[-1]]
            data = list(code.to_bytes(4, "big", signed=True))
            checksum = (sum(data) + 0x9B + self.bad_checksum) & 0xFF
            return [0, self.status, *data, checksum]
        return [0] * len(frame)

    def test_five_pairs_signed_scaling_and_capture(self):
        pairs = [(0, 1), (2, 3), (4, 5), (6, 7), (8, 9)]
        self.assertEqual(self.registers[0x03], 0x48)
        self.assertEqual(self.registers[0x05], 0x08)
        readings = read_scan(self.adc, pairs, 1, AutoGain(max_gain=32))
        self.assertEqual(self.mux_order, [0x01, 0x23, 0x45, 0x67, 0x89])
        self.assertEqual(readings[pairs[1]], 1.25)
        self.assertEqual(readings[pairs[2]], -1.25)
        self.assertEqual(readings[pairs[4]], -2.5)
        capture = readings.metadata["channels"]
        self.assertFalse(capture[pairs[2]]["clipped"])
        self.assertTrue(capture[pairs[3]]["clipped"])
        self.assertTrue(capture[pairs[4]]["clipped"])
        self.assertEqual(json.loads(capture[pairs[4]]["raw_counts"]), [-0x80000000])
        times = [capture[pair]["conversion_end_unix_s"] for pair in pairs]
        self.assertEqual(sorted(times), times)
        self.assertGreater(times[-1], times[0])

    def test_gain_setting_and_bad_frames(self):
        self.adc.set_gain(32)
        self.assertEqual(self.registers[0x05], 0x58)
        self.assertEqual(self.adc.read_voltage((2, 3)), 1.25 / 32)
        with self.assertRaises(ValueError):
            self.adc.set_gain(64)
        with self.assertRaises(ValueError):
            self.adc.read_voltage((8, 10))
        self.status = 0x00
        with self.assertRaisesRegex(OSError, "status"):
            self.adc.read_voltage((0, 1))
        self.status = 0x40
        self.bad_checksum = True
        with self.assertRaisesRegex(OSError, "checksum"):
            self.adc.read_voltage((0, 1))
