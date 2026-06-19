// HC-SR04 first-light sketch — single sensor on Arduino Mega 2560.
// Prints raw echo pulse width (microseconds) and decoded distance (cm) at ~10 Hz.
//
// Pins (default = D2/D3 silkscreen on the small digital header):
//   HC-SR04 VCC  -> Mega 5V
//   HC-SR04 GND  -> Mega GND
//   HC-SR04 Trig -> Mega digital pin TRIG (D2 default)
//   HC-SR04 Echo -> Mega digital pin ECHO (D3 default)
//
// Fallback pin pair (D22/D23 outer-corner of the 36-pin block) is what the
// z13 session used when the small-header silkscreen was illegible. Swap
// the #define values below if needed; wiring otherwise identical.

#define TRIG_PIN  22
#define ECHO_PIN  23

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
}

void loop() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);

  unsigned long duration_us = pulseIn(ECHO_PIN, HIGH, 30000UL);  // 30 ms timeout = ~5 m max
  if (duration_us == 0) {
    Serial.println("out of range / no echo");
  } else {
    float distance_cm = (duration_us * 0.0343f) / 2.0f;
    Serial.print(duration_us);
    Serial.print(" us  ");
    Serial.print(distance_cm, 1);
    Serial.println(" cm");
  }
  delay(100);
}
