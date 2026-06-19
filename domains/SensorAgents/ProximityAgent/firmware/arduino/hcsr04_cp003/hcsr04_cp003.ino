// HC-SR04 two-sensor sketch — alternating trigger with guard interval.
// For the CP-003 face-off reproduction (CLINICAL_IP_WAR_CHEST.md Section 5).
//
// Default pin assignment (z13 + desktop bench-verified):
//   Sensor A: Trig=D22, Echo=D23
//   Sensor B: Trig=D26, Echo=D27
//
// Wiring: VCC -> Mega 5V, GND -> Mega GND, Trig/Echo -> as defined below.
// No voltage divider needed (Mega is 5V logic).
//
// Output format (CSV-friendly): t_ms, A_us, A_cm, B_us, B_cm
//   (Use `arduino-cli monitor` then redirect to a file, or pipe through tee.)

#define TRIG_A  22
#define ECHO_A  23
#define TRIG_B  26
#define ECHO_B  27

const unsigned long GUARD_MS = 50;  // gap between A fire and B fire
                                    // — long enough for HC-SR04 residual echoes to die out
const unsigned long PULSEIN_TIMEOUT_US = 30000UL;  // ~5 m max range

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_A, OUTPUT);
  pinMode(ECHO_A, INPUT);
  pinMode(TRIG_B, OUTPUT);
  pinMode(ECHO_B, INPUT);
  Serial.println("t_ms,A_us,A_cm,B_us,B_cm");
}

unsigned long fire_and_measure(int trig_pin, int echo_pin) {
  digitalWrite(trig_pin, LOW);
  delayMicroseconds(2);
  digitalWrite(trig_pin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig_pin, LOW);
  return pulseIn(echo_pin, HIGH, PULSEIN_TIMEOUT_US);
}

void loop() {
  unsigned long t = millis();

  unsigned long a_us = fire_and_measure(TRIG_A, ECHO_A);
  delay(GUARD_MS);
  unsigned long b_us = fire_and_measure(TRIG_B, ECHO_B);

  float a_cm = (a_us == 0) ? -1.0f : (a_us * 0.0343f) / 2.0f;
  float b_cm = (b_us == 0) ? -1.0f : (b_us * 0.0343f) / 2.0f;

  Serial.print(t);          Serial.print(",");
  Serial.print(a_us);       Serial.print(",");
  Serial.print(a_cm, 1);    Serial.print(",");
  Serial.print(b_us);       Serial.print(",");
  Serial.println(b_cm, 1);

  delay(100);
}
