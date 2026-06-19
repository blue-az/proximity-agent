#include <Adafruit_TinyUSB.h>
#include <nrf_gpio.h>

// Control pin (020 / P0.20) and Pin to test (100 / P1.00)
static const uint32_t CONTROL_PIN = NRF_GPIO_PIN_MAP(0, 20); // Silkscreen 020
static const uint32_t TEST_PIN = NRF_GPIO_PIN_MAP(1, 0);     // Silkscreen 100

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000) {}

  // Disable QSPI to release pins
  NRF_QSPI->ENABLE = 0;
  NRF_QSPI->PSEL.CSN = 0xFFFFFFFF;
  NRF_QSPI->PSEL.SCK = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO0 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO1 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO2 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO3 = 0xFFFFFFFF;

  // Configure control pin as output and drive HIGH
  nrf_gpio_cfg(CONTROL_PIN, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(CONTROL_PIN);

  // Configure test pin (P1.00) as output and drive HIGH
  nrf_gpio_cfg(TEST_PIN, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(TEST_PIN);

  Serial.println("==================================================");
  Serial.println("PIN 100 DIAGNOSTIC TEST");
  Serial.println("==================================================");
  Serial.println("Both silkscreen pin 020 (P0.20) and silkscreen pin 100 (P1.00) are being driven HIGH (~3.3V) in software.");
  Serial.println("Please measure both pins with a multimeter against GND:");
  Serial.println("  1. Measure pin 020 (known good pin): should read ~3.3V.");
  Serial.println("  2. Measure pin 100 (test pin): if it reads ~0V, it is dead.");
}

void loop() {
  // Keep driving them HIGH
  nrf_gpio_pin_set(CONTROL_PIN);
  nrf_gpio_pin_set(TEST_PIN);
  Serial.println("Driving 020 and 100 HIGH... [OK]");
  delay(2000);
}
