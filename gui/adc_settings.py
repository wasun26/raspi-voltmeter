"""Board and conversion-rate preferences for the desktop application."""
from PyQt6.QtWidgets import QComboBox, QDialog, QDialogButtonBox, QFormLayout, QLabel

from config import adc_settings
from hardware.adc import ADS1256
from hardware.ads1263 import ADS1263


class AdcSettingsDialog(QDialog):
    def __init__(self, preferences, parent=None):
        super().__init__(parent)
        self.setWindowTitle("ADC settings")
        self._rates = dict(preferences["data_rates"])
        self._rate_profile = None

        form = QFormLayout(self)
        self.board = QComboBox()
        self.board.addItem("ADS1256 · Waveshare High-Precision AD/DA Board", "ads1256")
        self.board.addItem("ADS1263 · Waveshare High-Precision AD HAT (18983)", "ads1263")
        self.board.addItem("Auto · ADS1263 with simulation fallback", "auto")
        self.board.addItem("MockAdc · Simulation", "mock")
        self.board.setCurrentIndex(self.board.findData(preferences["type"]))
        form.addRow("ADC board", self.board)
        self.data_rate = QComboBox()
        form.addRow("ADC data rate", self.data_rate)
        self.board.currentIndexChanged.connect(self._update_rates)
        self._update_rates()

        hint = QLabel("Changes take effect after restart. Set scans per second in Measurement.")
        hint.setWordWrap(True)
        form.addRow(hint)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        apply_button = buttons.addButton("Apply and restart", QDialogButtonBox.ButtonRole.AcceptRole)
        apply_button.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        form.addRow(buttons)

    def _remember_rate(self):
        if self._rate_profile is None:
            return
        rate = self.data_rate.currentData()
        if rate is None:
            self._rates.pop(self._rate_profile, None)
        else:
            self._rates[self._rate_profile] = rate

    def _update_rates(self):
        self._remember_rate()
        board = self.board.currentData()
        self.data_rate.clear()
        self.data_rate.setEnabled(board != "mock")
        if board == "mock":
            self._rate_profile = None
            self.data_rate.addItem("Simulated")
            return

        self._rate_profile = "ads1256" if board == "ads1256" else "ads1263"
        rates = ADS1256.DRATE_MAP if board == "ads1256" else ADS1263.DATA_RATES
        default_rate = adc_settings(self._rate_profile)["data_rate"]
        self.data_rate.addItem(f"Board default ({default_rate:g} SPS)")
        for rate in sorted(rates):
            self.data_rate.addItem(f"{rate:g} SPS", rate)
        saved = self._rates.get(self._rate_profile)
        if saved is not None:
            self.data_rate.setCurrentIndex(self.data_rate.findData(min(rates, key=lambda sps: abs(sps - saved))))

    def preferences(self):
        self._remember_rate()
        return {"type": self.board.currentData(), "data_rates": dict(self._rates)}
