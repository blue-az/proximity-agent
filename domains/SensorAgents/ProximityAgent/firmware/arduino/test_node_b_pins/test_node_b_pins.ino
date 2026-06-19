#include <Adafruit_TinyUSB.h>
#include <nrf_gpio.h>

static const uint32_t TRIG_PIN = NRF_GPIO_PIN_MAP(0, 20);  // Silkscreen 020
static const uint32_t ECHO_PIN = NRF_GPIO_PIN_MAP(0, 22);  // Silkscreen 022
static const uint32_t GND_PIN  = NRF_GPIO_PIN_MAP(0, 24);  // Silkscreen 024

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

  // Configure and drive all three pins HIGH (~3.3V)
  nrf_gpio_cfg(TRIG_PIN, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(TRIG_PIN);

  nrf_gpio_cfg(ECHO_PIN, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(ECHO_PIN);

  nrf_gpio_cfg(GND_PIN, NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(GND_PIN);

  Serial.println("==================================================");
  Serial.println("NODE B PIN DIAGNOSTIC TEST");
  Serial.println("==================================================");
  Serial.println("Driving silkscreen pins 020, 022, and 024 HIGH (~3.3V).");
  Serial.println("Please measure each pin vs a native GND pin on the board:");
  Serial.println("  1. Measure pin 020: should read ~3.3V.");
  Serial.println("  2. Measure pin 022: should read ~3.3V.");
  Serial.println("  3. Measure pin 024: should read ~3.3V.");
}

void loop() {
  nrf_gpio_pin_set(TRIG_PIN);
  nrf_gpio_pin_set(ECHO_PIN);
  nrf_gpio_pin_set(GND_PIN);
  Serial.println("Driving 020, 022, 024 HIGH...");
  delay(2000);
}
