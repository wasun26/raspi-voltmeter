"""Select the shared ADC backend for the GUI and terminal."""
from hardware.adc import ADS1256, MockAdc
from hardware.ads1263 import ADS1263


def adc_driver(adc_type):
    if adc_type == "ads1256":
        return ADS1256
    if adc_type in ("ads1263", "auto", "mock"):
        return ADS1263
    raise ValueError(f"Unsupported ADC type: {adc_type}")


def create_adc(settings):
    adc_type = settings["type"]
    driver = adc_driver(adc_type)
    if settings["gain"] not in (1, 2, 4, 8, 16, 32, 64) or settings["gain"] > driver.max_gain:
        raise ValueError(f"Unsupported {driver.__name__} gain: {settings['gain']}")
    fallback = None
    if adc_type != "mock":
        keys = ("spi_bus", "spi_device", "drdy_pin", "reset_pin", "cs_pin", "vref", "gain",
                "data_rate", "single_ended", "spi_hz", "validate_chip_id", "expected_chip_id")
        driver_args = {key: settings[key] for key in keys}
        try:
            return driver(**driver_args), None
        except Exception as exc:
            if adc_type != "auto":
                raise RuntimeError(f"{driver.__name__} initialization failed: {exc}") from exc
            fallback = exc

    return create_mock_adc(settings, driver), fallback


def create_mock_adc(settings, driver):
    adc = MockAdc(amplitude=settings["mock_amplitude"], offset=settings["mock_offset"],
                  vref=settings["vref"], gain=settings["gain"], single_ended=settings["single_ended"])
    adc.input_count = driver.input_count
    adc.max_gain = driver.max_gain
    adc.max_code = driver.max_code
    adc.differential_scale = driver.differential_scale
    return adc
