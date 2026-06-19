// vl53l1x_dual_sensor.ino — Dual sensor exploration sketch
//
// Runs VL53L1X (laser ToF, I2C) and RCWL-1601 (acoustic, GPIO)
// simultaneously on one nRF52840 Teyleten board, printing both
// readings over USB serial for side-by-side comparison.
//
// RCWL-1601 wiring (same as proximity bench, unchanged):
//   VCC  -> 3.3V rail
//   GND  -> GND
//   Trig -> silkscreen 020 (P0.20)
//   Echo -> silkscreen 022 (P0.22)
//
// VL53L1X wiring (I2C — pads verified live by GPIO probe on this board):
//   VIN  -> 3.3V rail
//   GND  -> GND
//   SDA  -> silkscreen 008 (P0.08)
//   SCL  -> silkscreen 031 (P0.31)
//   INT  -> not connected
//   SHUT -> not connected (float = sensor on)
//
// NOTE: Wire.setPins() takes Arduino D-indices that the core maps through
// g_ADigitalPinMap to Nordic pins — NOT raw P0.xx numbers. So 008/031 are
// passed as setPins(12, 21). Silkscreen 029 probed DEAD on this clone (~0 V);
// 006 (P0.06 = D11) is a verified-live backup for SDA. Pads 104/106/111 are
// live as GPIO but absent from the Feather pin map, so Wire cannot route to
// them. Run an I2C scanner first to confirm the sensor answers at 0x29.
//
// Library required: Pololu VL53L1X library (search "VL53L1X" in Library Manager)
// FQBN: adafruit:nrf52:feather52840
//
// Output format (CSV over USB serial at 115200):
//   t_ms,rcwl_mm,vl53_mm

#include <Wire.h>
#include <VL53L1X.h>
#include <nrf_gpio.h>

// ---------------------------------------------------------------------------
// RCWL-1601 pins (raw Nordic numbers)
// ---------------------------------------------------------------------------
static const uint32_t TRIG_PIN = NRF_GPIO_PIN_MAP(0, 20);  // silkscreen 020
static const uint32_t ECHO_PIN = NRF_GPIO_PIN_MAP(0, 22);  // silkscreen 022

// ---------------------------------------------------------------------------
// VL53L1X I2C pins — Arduino D-indices for Wire.setPins(), NOT raw P0.xx.
// g_ADigitalPinMap[12] = P0.08 (008), g_ADigitalPinMap[21] = P0.31 (031).
// ---------------------------------------------------------------------------
static const int SDA_PIN = 12;  // D12 -> P0.08 (silkscreen 008)
static const int SCL_PIN = 21;  // D21 -> P0.31 (silkscreen 031)

// ---------------------------------------------------------------------------
// VL53L1X
// ---------------------------------------------------------------------------
VL53L1X tof;
static bool tof_ok = false;  // true only if init() succeeded — gates I2C in loop()

// ---------------------------------------------------------------------------
// RCWL-1601 / HC-SR04 compatible ranging
// ---------------------------------------------------------------------------
static unsigned long pulseInRaw(uint32_t nrf_pin, unsigned long timeout_us) {
  const uint32_t cycles_per_us = F_CPU / 1000000UL;
  unsigned long t0 = DWT->CYCCNT;
  while (nrf_gpio_pin_read(nrf_pin) == 0) {
    if ((DWT->CYCCNT - t0) / cycles_per_us > timeout_us) return 0;
  }
  t0 = DWT->CYCCNT;
  while (nrf_gpio_pin_read(nrf_pin) == 1) {
    if ((DWT->CYCCNT - t0) / cycles_per_us > timeout_us) return 0;
  }
  return (DWT->CYCCNT - t0) / cycles_per_us;
}

static int32_t read_rcwl_mm() {
  nrf_gpio_pin_clear(TRIG_PIN);
  delayMicroseconds(2);
  nrf_gpio_pin_set(TRIG_PIN);
  delayMicroseconds(10);
  nrf_gpio_pin_clear(TRIG_PIN);

  unsigned long echo_us = pulseInRaw(ECHO_PIN, 12000UL);
  if (echo_us == 0) return -1;
  return (int32_t)(echo_us * 343UL / 2000UL);  // mm
}

// ---------------------------------------------------------------------------
// Setup
// ---------------------------------------------------------------------------
void setup() {
  // DWT cycle counter for pulseInRaw
  CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
  DWT->CYCCNT = 0;
  DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

  Serial.begin(115200);
  while (!Serial && millis() < 3000) {}

  Serial.println("# vl53l1x_dual_sensor starting");
  Serial.println("# RCWL-1601: 020=Trig, 022=Echo, VCC=017(driven HIGH), GND=024(driven LOW)");
  Serial.println("# VL53L1X: 008=SDA, 031=SCL (D12/D21, probe-verified)");

  // QSPI shadows P0.17/P0.20/P0.22 on this clone — release them so the RCWL
  // pins (and the 017 VCC rail) are GPIO-controllable. Same as the proximity
  // firmware's bring-up.
  NRF_QSPI->ENABLE = 0;
  NRF_QSPI->PSEL.CSN = 0xFFFFFFFF;
  NRF_QSPI->PSEL.SCK = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO0 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO1 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO2 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO3 = 0xFFFFFFFF;

  // RCWL-1601 GPIO power rails: drive 017 HIGH (VCC) and 024 LOW (GND), the
  // proven-working scheme from hcsr04_ble_peripheral.
  nrf_gpio_cfg(NRF_GPIO_PIN_MAP(0, 17), NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(NRF_GPIO_PIN_MAP(0, 17));
  nrf_gpio_cfg(NRF_GPIO_PIN_MAP(0, 24), NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_clear(NRF_GPIO_PIN_MAP(0, 24));

  // RCWL-1601 Trig/Echo
  nrf_gpio_cfg_output(TRIG_PIN);
  nrf_gpio_pin_clear(TRIG_PIN);
  nrf_gpio_cfg_input(ECHO_PIN, NRF_GPIO_PIN_PULLDOWN);

  // VL53L1X I2C
  Wire.setPins(SDA_PIN, SCL_PIN);
  Wire.begin();

  tof.setTimeout(500);
  if (!tof.init()) {
    Serial.println("# ERROR: VL53L1X not found at 0x29 — check SDA/SCL pins");
    Serial.println("# Continuing with RCWL-1601 only (I2C reads skipped)");
  } else {
    tof.setDistanceMode(VL53L1X::Long);
    tof.setMeasurementTimingBudget(50000);  // 50ms
    tof.startContinuous(50);
    tof_ok = true;
    Serial.println("# VL53L1X OK");
  }

  Serial.println("t_ms,rcwl_mm,vl53_mm");
}

// ---------------------------------------------------------------------------
// Loop
// ---------------------------------------------------------------------------
void loop() {
  // Re-assert RCWL power rails each cycle (safety guard, matches proximity fw).
  nrf_gpio_pin_set(NRF_GPIO_PIN_MAP(0, 17));
  nrf_gpio_pin_clear(NRF_GPIO_PIN_MAP(0, 24));

  int32_t rcwl_mm = read_rcwl_mm();

  // Only touch the I2C bus if the sensor initialised — a removed/absent
  // VL53L1X must not block loop() on a hung TWI transaction.
  int32_t vl53_mm = -1;
  if (tof_ok && tof.dataReady()) {
    vl53_mm = (int32_t)tof.read(false);
    if (tof.ranging_data.range_status != VL53L1X::RangeValid) {
      vl53_mm = -1;
    }
  }

  Serial.print(millis());
  Serial.print(",");
  Serial.print(rcwl_mm);
  Serial.print(",");
  Serial.println(vl53_mm);

  delay(50);  // ~20Hz
}
