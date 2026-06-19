// HC-SR04 first-light sketch — single sensor on Teyleten Pro Micro nRF52840.
// PROX-BENCH-003 Step 3: prove one nRF52840 node can power, trigger, read,
// and report distance from one HC-SR04 over USB serial.
//
// Target: Adafruit nRF52 core, FQBN adafruit:nrf52:feather52840
// (the Teyleten Pro Micro is a nice!nano clone; the Feather Express FQBN
//  shares the nRF52840 chip and Adafruit bootloader, with compatible pin
//  abstractions).
//
// IMPORTANT — Voltage compatibility:
//   nRF52840 GPIOs are NOT 5 V tolerant. HC-SR04 outputs 5 V on Echo.
//   You MUST use a voltage divider on the Echo line to bring it down to
//   ≤ 3.3 V before it touches the nRF52840 pin.
//
//   Recommended: 1 kΩ (Echo to node) + 2 kΩ (node to GND) → ~3.3 V at the node.
//   Or: 1 kΩ + 1 kΩ → 2.5 V (still well above the nRF52840's V_IH threshold).
//
//   Trig at 3.3 V is fine — HC-SR04's trigger threshold is around 2 V, and
//   driving the Trig pin directly from the nRF52840 GPIO works in practice.
//
// Power:
//   USB-powered for first-light (PROX-BENCH-003 charter, Step-1 decisions).
//   HC-SR04 VCC -> nRF52840 board's VBUS pin (5 V from USB).
//   Do NOT use the 3.3 V output for HC-SR04 VCC; the sensor won't trigger
//   reliably at 3.3 V.
//
// Pin assignment (default, verify against your board's silkscreen):
//   HC-SR04 VCC  -> nRF52840 VBUS  (5 V from USB)
//   HC-SR04 GND  -> nRF52840 GND
//   HC-SR04 Trig -> nRF52840 D2    (any GPIO; 3.3 V drive is OK)
//   HC-SR04 Echo -> divider node   (1k+2k or 1k+1k) -> nRF52840 D3
//
// If your Teyleten board labels pins differently, change the #defines below
// to match the silkscreen. The nRF52840 has plenty of GPIO; any digital pin
// works for both Trig and Echo (pulseIn doesn't require an interrupt-capable
// pin).
//
// Acceptance test:
//   Hold a flat target (book, wall) at 10, 20, 50, 100 cm from the sensor.
//   Serial monitor at 115200 baud should print stable readings within
//   ±1 cm of the tape measure — same precision the Mega 2560 bench
//   achieved (PROX-BENCH-002 reference).

// Adafruit nRF52 BSP 1.7.0 does not auto-link the TinyUSB CDC symbols
// referenced by `Serial`; the explicit include forces them in.
#include <Adafruit_TinyUSB.h>

#define TRIG_PIN  2
#define ECHO_PIN  3

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000) {
    // wait briefly for the USB CDC serial to enumerate, but don't hang
    // forever if no host is attached
  }
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  Serial.println("hcsr04_firstlight_nrf52840 — PROX-BENCH-003 Step 3");
  Serial.println("t_ms,echo_us,distance_cm");
}

void loop() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long duration_us = pulseIn(ECHO_PIN, HIGH, 30000UL);  // 30 ms = ~5 m
  if (duration_us == 0) {
    Serial.print(millis());
    Serial.println(",0,-1.0");
  } else {
    float distance_cm = (duration_us * 0.0343f) / 2.0f;
    Serial.print(millis());
    Serial.print(",");
    Serial.print(duration_us);
    Serial.print(",");
    Serial.println(distance_cm, 1);
  }
  delay(100);
}
