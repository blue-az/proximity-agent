// nRF52840 GPIO routing proof — all-HIGH static mode.
//
// Holds every safe candidate GPIO HIGH continuously after boot. No phase
// cycling. Operator probes each silkscreen pin against GND at any pace.
//
// HC-SR04 disconnected for this test.
//
// Procedure: red probe on each silkscreen pin, black on GND, expect:
//   ~3.3 V  → silkscreen label maps correctly to a driveable chip GPIO
//   ~0 V    → silkscreen label does NOT map to the firmware-driven chip pin
//
// Pins driven HIGH (raw Nordic via nrf_gpio_pin_set):
//   P0.02, P0.11, P0.17, P0.20, P0.22, P0.24, P0.29, P0.31
//   P1.00, P1.04, P1.06, P1.11, P1.13, P1.15
//
// Skipped (and why):
//   006 (P0.06)  — UART TX default; driving it could disrupt future debug serial
//   008 (P0.08)  — GND-bridged on this board; driving HIGH into a short
//                  could damage the GPIO output driver
//   009 (P0.09)  — NFC pin (NFC1 default); requires extra config to use as GPIO
//   010 (P0.10)  — NFC pin (NFC2 default); same reason
//
// Known references from prior test (held to confirm this sketch agrees):
//   020 — should read ~3.3 V (working baseline)
//   022, 024 — should read ~0 V (broken silkscreen labels)
//
// FQBN: adafruit:nrf52:feather52840

#include <Adafruit_TinyUSB.h>
#include <nrf_gpio.h>

static const uint32_t PINS[] = {
  NRF_GPIO_PIN_MAP(0,  2),  // silkscreen 002
  NRF_GPIO_PIN_MAP(0, 11),  // silkscreen 011
  NRF_GPIO_PIN_MAP(0, 17),  // silkscreen 017
  NRF_GPIO_PIN_MAP(0, 20),  // silkscreen 020  (known good)
  NRF_GPIO_PIN_MAP(0, 22),  // silkscreen 022  (known bad — control)
  NRF_GPIO_PIN_MAP(0, 24),  // silkscreen 024  (known bad — control)
  NRF_GPIO_PIN_MAP(0, 29),  // silkscreen 029
  NRF_GPIO_PIN_MAP(0, 31),  // silkscreen 031
  NRF_GPIO_PIN_MAP(1,  0),  // silkscreen 100
  NRF_GPIO_PIN_MAP(1,  4),  // silkscreen 104
  NRF_GPIO_PIN_MAP(1,  6),  // silkscreen 106
  NRF_GPIO_PIN_MAP(1, 11),  // silkscreen 111
  NRF_GPIO_PIN_MAP(1, 13),  // silkscreen 113
  NRF_GPIO_PIN_MAP(1, 15),  // silkscreen 115
};
static const size_t NUM_PINS = sizeof(PINS) / sizeof(PINS[0]);

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000) {}

  for (size_t i = 0; i < NUM_PINS; i++) {
    nrf_gpio_cfg_output(PINS[i]);
    nrf_gpio_pin_set(PINS[i]);  // drive HIGH immediately and hold
  }

  Serial.println("nrf52840_gpio_probe — all-HIGH static mode");
  Serial.println("14 pins held HIGH: 002 011 017 020 022 024 029 031 100 104 106 111 113 115");
  Serial.println("probe each silkscreen pin vs GND; ~3.3V means mapping works");
}

void loop() {
  // Hold state; print heartbeat once a second so operator can confirm
  // the sketch is still running.
  Serial.println("heartbeat");
  delay(1000);
}
