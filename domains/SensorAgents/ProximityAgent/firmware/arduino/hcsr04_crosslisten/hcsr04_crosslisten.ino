// HC-SR04 cross-listen probe — does sensor B's receiver hear sensor A's
// outbound pulse directly (and vice versa)?
//
// This is the actual CP-003 test, per the design in
// docs/handoffs/z13_to_desktop_hcsr04_status.md.
//
// Each loop iteration fires four shots with 50 ms guards:
//   1. Trig A, listen on A's echo  → normal reflection baseline (A_self)
//   2. Trig A, listen on B's echo  → cross-listen A→B
//   3. Trig B, listen on B's echo  → normal reflection baseline (B_self)
//   4. Trig B, listen on A's echo  → cross-listen B→A
//
// Reading interpretation:
//   - For A_self / B_self: standard round-trip ToF, distance_cm = us * 0.0343 / 2
//   - For A_to_B / B_to_A: if cross-listen works, B's receiver picks up A's
//     pulse one-way, so duration ≈ separation_cm / 0.0343 (no /2).
//     With the same /2 math applied, the reported distance is HALF the
//     true separation. At 17 cm separation: expect ~8.5 cm reading.
//   - For A_to_B / B_to_A: if cross-listen does not work, expect timeouts
//     (us=0, cm=-1.0). That outcome confirms the bench result and closes
//     the empirical question.
//
// Output CSV: t_ms,A_self_us,A_self_cm,A_to_B_us,A_to_B_cm,B_self_us,B_self_cm,B_to_A_us,B_to_A_cm

#define TRIG_A  22
#define ECHO_A  23
#define TRIG_B  26
#define ECHO_B  27

const unsigned long GUARD_MS = 50;
const unsigned long PULSEIN_TIMEOUT_US = 30000UL;

void setup() {
  Serial.begin(115200);
  pinMode(TRIG_A, OUTPUT);
  pinMode(ECHO_A, INPUT);
  pinMode(TRIG_B, OUTPUT);
  pinMode(ECHO_B, INPUT);
  Serial.println("t_ms,A_self_us,A_self_cm,A_to_B_us,A_to_B_cm,B_self_us,B_self_cm,B_to_A_us,B_to_A_cm");
}

unsigned long fire_and_listen(int trig_pin, int echo_pin) {
  digitalWrite(trig_pin, LOW);
  delayMicroseconds(2);
  digitalWrite(trig_pin, HIGH);
  delayMicroseconds(10);
  digitalWrite(trig_pin, LOW);
  return pulseIn(echo_pin, HIGH, PULSEIN_TIMEOUT_US);
}

float to_cm(unsigned long us) {
  return (us == 0) ? -1.0f : (us * 0.0343f) / 2.0f;
}

void loop() {
  unsigned long t = millis();

  unsigned long a_self = fire_and_listen(TRIG_A, ECHO_A);
  delay(GUARD_MS);
  unsigned long a_to_b = fire_and_listen(TRIG_A, ECHO_B);
  delay(GUARD_MS);
  unsigned long b_self = fire_and_listen(TRIG_B, ECHO_B);
  delay(GUARD_MS);
  unsigned long b_to_a = fire_and_listen(TRIG_B, ECHO_A);

  Serial.print(t);                  Serial.print(",");
  Serial.print(a_self);             Serial.print(",");
  Serial.print(to_cm(a_self), 1);   Serial.print(",");
  Serial.print(a_to_b);             Serial.print(",");
  Serial.print(to_cm(a_to_b), 1);   Serial.print(",");
  Serial.print(b_self);             Serial.print(",");
  Serial.print(to_cm(b_self), 1);   Serial.print(",");
  Serial.print(b_to_a);             Serial.print(",");
  Serial.println(to_cm(b_to_a), 1);

  delay(200);
}
