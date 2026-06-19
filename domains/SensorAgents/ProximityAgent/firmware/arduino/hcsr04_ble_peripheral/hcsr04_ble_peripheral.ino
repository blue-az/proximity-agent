// HC-SR04 BLE peripheral — nRF52840 node for PROX-BENCH-003.
//
// One of two body-worn nodes for the PROX-BENCH-003 phase. Each node:
//   - Reads its HC-SR04 distance via Nordic GPIO HAL on verified-good pins.
//   - Advertises a custom BLE service with one distance characteristic.
//   - Updates the characteristic value at ~10 Hz and notifies subscribers.
//   - Also prints CSV-style serial output (t_ms,echo_us,distance_mm) over
//     USB CDC for bench bring-up and offline debug.
//
// Two nodes run identical firmware with only NODE_ID changed: "A" or "B".
// Set it via the build-time #define below (or via -DNODE_ID="\"B\"" on
// the compile command for the second board). The advertised device name
// includes NODE_ID so the laptop-side BLECaptureSource (in
// prox_ble_capture.py) can distinguish the two peripherals.
//
// FQBN: adafruit:nrf52:feather52840 (same as the rest of PROX-BENCH-003).
//
// Wire format on the distance characteristic:
//   little-endian int32 millimetres
//   value < 0 (typically -1) = no echo / timeout sentinel
//   The laptop-side _decode_distance_mm() in prox_ble_capture.py expects
//   exactly this format.
//
// Pin assignment (Teyleten silkscreen, verified working per PROX-BENCH-003
// Step 3 attempt log, ffe3aa1):
//   HC-SR04 VCC  -> external USB 5 V (RAW pin not routed on this clone)
//   HC-SR04 GND  -> Teyleten GND + external USB GND (common rail)
//   HC-SR04 Trig -> Teyleten 020   (P0.20, GPIO output)
//   HC-SR04 Echo -> 1 kΩ + 2 kΩ divider -> Teyleten 022 (P0.22, GPIO input)
//
// Status: skeleton flashable and locally-verifiable over USB serial today.
// The BLE side is exercised at the bench by the laptop subscriber; not
// unit-tested here.

#include <Adafruit_TinyUSB.h>
#include <bluefruit.h>
#include <nrf_gpio.h>
#include <Wire.h>
#include <VL53L1X.h>

// ---------------------------------------------------------------------------
// Compile-time node identity (change to "B" for the second board)
// ---------------------------------------------------------------------------
#ifndef NODE_ID
#define NODE_ID "A"
#endif

#define DEVICE_NAME ("ProxBench003-" NODE_ID)

// ---------------------------------------------------------------------------
// HC-SR04 wiring (raw Nordic pin numbers; bypasses Arduino pin map)
// ---------------------------------------------------------------------------
static const uint32_t TRIG_PIN = NRF_GPIO_PIN_MAP(0, 20);  // silkscreen 020
static const uint32_t ECHO_PIN_22 = NRF_GPIO_PIN_MAP(0, 22);  // silkscreen 022
static const uint32_t ECHO_PIN_24 = NRF_GPIO_PIN_MAP(0, 24);  // silkscreen 024

// Drive all safe candidate GPIO pins to bypass physical mapping issues.
// NOTE: silkscreen 031 is intentionally omitted — it is the VL53L1X I2C SCL
// line (see VL53 section below) and must be left to the TWIM peripheral.
static const uint32_t BUZZER_PINS[] = {
  NRF_GPIO_PIN_MAP(0, 2),   // silkscreen 002
  NRF_GPIO_PIN_MAP(0, 11),  // silkscreen 011
  NRF_GPIO_PIN_MAP(0, 17),  // silkscreen 017
  NRF_GPIO_PIN_MAP(0, 29),  // silkscreen 029
  NRF_GPIO_PIN_MAP(1, 0),   // silkscreen 100
  NRF_GPIO_PIN_MAP(1, 4),   // silkscreen 104
  NRF_GPIO_PIN_MAP(1, 6),   // silkscreen 106
  NRF_GPIO_PIN_MAP(1, 11),  // silkscreen 111
  NRF_GPIO_PIN_MAP(1, 13),  // silkscreen 113
  NRF_GPIO_PIN_MAP(1, 15),  // silkscreen 115
};
static const size_t NUM_BUZZER_PINS = sizeof(BUZZER_PINS) / sizeof(BUZZER_PINS[0]);

static const unsigned long PULSE_TIMEOUT_US = 12000UL;      // ~2 m (prev 30ms, blocked BLE)
static const int32_t DISTANCE_TIMEOUT_MM = -1;              // sentinel

// Stage 2: matched-distance trigger thresholds.
// TARGET_DISTANCE_MM: each board's local reading must be <= this to be "in range".
// MATCH_TOLERANCE_MM: local and remote readings must agree within this margin for
// the matched-distance trigger to fire. Sensors facing each other across an empty
// bench typically read ~5 mm apart; 30 mm leaves room for jitter without producing
// false matches on asymmetric targets.
static const int32_t TARGET_DISTANCE_MM = 457;  // 18 in
static const int32_t MATCH_TOLERANCE_MM = 30;

// ---------------------------------------------------------------------------
// VL53L1X laser ToF — second sensor, I2C. Logged alongside the ultrasonic;
// does NOT (yet) feed the matched-distance buzzer trigger.
// Wire.setPins() takes Arduino D-indices, NOT raw P0.xx numbers:
//   g_ADigitalPinMap[12] = P0.08 (silkscreen 008) = SDA
//   g_ADigitalPinMap[21] = P0.31 (silkscreen 031) = SCL  (removed from BUZZER_PINS)
// ---------------------------------------------------------------------------
static const int VL53_SDA_PIN = 12;  // D12 -> P0.08 (008)
static const int VL53_SCL_PIN = 21;  // D21 -> P0.31 (031)
VL53L1X tof;
static bool tof_ok = false;  // true only if init() succeeded — gates I2C in loop()

// ---------------------------------------------------------------------------
// BLE service + characteristic UUIDs (v4 random; arbitrary but project-stable)
// ---------------------------------------------------------------------------
// Service:    7b86e0b5-c1e4-4f60-9c2b-3a1d7e5f0001
// Distance:   7b86e0b5-c1e4-4f60-9c2b-3a1d7e5f0002
static const uint8_t SERVICE_UUID[16] = {
  0x01, 0x00, 0x5f, 0x7e, 0x1d, 0x3a, 0x2b, 0x9c,
  0x60, 0x4f, 0xe4, 0xc1, 0xb5, 0xe0, 0x86, 0x7b,
};
static const uint8_t DISTANCE_CHAR_UUID[16] = {
  0x02, 0x00, 0x5f, 0x7e, 0x1d, 0x3a, 0x2b, 0x9c,
  0x60, 0x4f, 0xe4, 0xc1, 0xb5, 0xe0, 0x86, 0x7b,
};

BLEService        distanceService(SERVICE_UUID);
BLECharacteristic distanceChar(DISTANCE_CHAR_UUID);

// Central-role client objects for receiving the other board's distance.
// Same UUIDs — both nodes expose and consume the same service.
BLEClientService        remoteService(SERVICE_UUID);
BLEClientCharacteristic remoteChar(DISTANCE_CHAR_UUID);

// Updated by the notify callback when the remote board sends us its distance.
// DISTANCE_TIMEOUT_MM = -1 means we have no current reading from the peer
// (not connected, or peer is reporting timeout).
volatile int32_t remote_distance_mm = DISTANCE_TIMEOUT_MM;
volatile bool    remote_connected   = false;

// ---------------------------------------------------------------------------
// HC-SR04 protocol — polled pulseIn equivalent on raw Nordic pins
// ---------------------------------------------------------------------------
static unsigned long pulseInRaw(uint32_t nrf_pin, unsigned long timeout_us) {
  const uint32_t cycles_per_us = F_CPU / 1000000UL;
  const uint32_t timeout_cycles = timeout_us * cycles_per_us;
  uint32_t wait_start = DWT->CYCCNT;
  while (nrf_gpio_pin_read(nrf_pin) == 0) {
    if ((uint32_t)(DWT->CYCCNT - wait_start) > timeout_cycles) return 0;
  }
  uint32_t pulse_start = DWT->CYCCNT;
  while (nrf_gpio_pin_read(nrf_pin) == 1) {
    if ((uint32_t)(DWT->CYCCNT - pulse_start) > timeout_cycles) return 0;
  }
  return (uint32_t)(DWT->CYCCNT - pulse_start) / cycles_per_us;
}

// Fires one trigger pulse, reads echo, returns distance in mm.
// DISTANCE_TIMEOUT_MM (-1) on no echo. ``echo_us_out`` captures the raw
// pulseIn duration for debug-serial logging.
static int32_t read_distance_mm(uint32_t echo_pin, unsigned long *echo_us_out) {
  nrf_gpio_pin_clear(TRIG_PIN);
  delayMicroseconds(2);
  nrf_gpio_pin_set(TRIG_PIN);
  delayMicroseconds(10);
  nrf_gpio_pin_clear(TRIG_PIN);

  unsigned long echo_us = pulseInRaw(echo_pin, PULSE_TIMEOUT_US);
  if (echo_us_out) *echo_us_out = echo_us;
  if (echo_us == 0) return DISTANCE_TIMEOUT_MM;

  // distance_mm = echo_us * 0.343 mm/us / 2
  // (10x the cm-from-us factor 0.0343, then halved for round-trip)
  return (int32_t)((echo_us * 343UL) / 2000UL);
}

// ---------------------------------------------------------------------------
// BLE central-side callbacks (for receiving the peer board's distance)
// ---------------------------------------------------------------------------
static void central_scan_callback(ble_gap_evt_adv_report_t* report) {
  // Scanner is configured to filter on remoteService UUID, so any callback
  // here means we found a peripheral with our service. The BLE radio can't
  // hear its own advertisements, so this is always the other board.
  Bluefruit.Central.connect(report);
}

static void central_connect_callback(uint16_t conn_handle) {
  if (!remoteService.discover(conn_handle)) {
    Bluefruit.disconnect(conn_handle);
    return;
  }
  if (!remoteChar.discover()) {
    Bluefruit.disconnect(conn_handle);
    return;
  }
  if (!remoteChar.enableNotify()) {
    Bluefruit.disconnect(conn_handle);
    return;
  }
  remote_connected = true;
  Serial.println("# central: connected to peer, notifications enabled");
}

static void central_disconnect_callback(uint16_t conn_handle, uint8_t reason) {
  (void)conn_handle;
  (void)reason;
  remote_connected = false;
  remote_distance_mm = DISTANCE_TIMEOUT_MM;
  Serial.println("# central: peer disconnected");
}

static void central_notify_callback(BLEClientCharacteristic* chr, uint8_t* data, uint16_t len) {
  (void)chr;
  if (len < 4) return;
  int32_t v = 0;
  v |= (int32_t)data[0];
  v |= ((int32_t)data[1]) << 8;
  v |= ((int32_t)data[2]) << 16;
  v |= ((int32_t)data[3]) << 24;
  remote_distance_mm = v;
}

// ---------------------------------------------------------------------------
// BLE setup
// ---------------------------------------------------------------------------
static void start_advertising() {
  Bluefruit.Advertising.addFlags(BLE_GAP_ADV_FLAGS_LE_ONLY_GENERAL_DISC_MODE);
  Bluefruit.Advertising.addTxPower();
  Bluefruit.Advertising.addService(distanceService);
  Bluefruit.ScanResponse.addName();
  Bluefruit.Advertising.restartOnDisconnect(true);
  Bluefruit.Advertising.setInterval(32, 244);  // 20 ms ~ 152.5 ms
  Bluefruit.Advertising.setFastTimeout(30);
  Bluefruit.Advertising.start(0);              // 0 = no timeout, advertise forever
}

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000) {}

  // The core's default micros() source is RTOS-tick resolution; echo timing needs the CPU counter.
  dwt_enable();

  // Direct plug-in: 017 (VCC) driven HIGH, 024 (GND) driven LOW
  // Disable QSPI to release pins P0.17, P0.20, P0.22
  NRF_QSPI->ENABLE = 0;
  NRF_QSPI->PSEL.CSN = 0xFFFFFFFF;
  NRF_QSPI->PSEL.SCK = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO0 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO1 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO2 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO3 = 0xFFFFFFFF;

  nrf_gpio_cfg(NRF_GPIO_PIN_MAP(0, 17), NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(NRF_GPIO_PIN_MAP(0, 17));

  nrf_gpio_cfg(NRF_GPIO_PIN_MAP(0, 24), NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_clear(NRF_GPIO_PIN_MAP(0, 24));

  nrf_gpio_cfg_output(TRIG_PIN);
  nrf_gpio_pin_clear(TRIG_PIN);
  nrf_gpio_cfg_input(ECHO_PIN_22, NRF_GPIO_PIN_PULLDOWN);

  for (size_t i = 0; i < NUM_BUZZER_PINS; i++) {
    nrf_gpio_cfg_output(BUZZER_PINS[i]);
    nrf_gpio_pin_clear(BUZZER_PINS[i]);
  }

  // VL53L1X laser ToF on I2C (SDA=008, SCL=031). Guard with tof_ok so an
  // absent sensor can't hang loop() on a dead bus. Must run after the GPIO
  // setup above so SCL/031 is no longer touched by the (now-trimmed) buzzer pins.
  Wire.setPins(VL53_SDA_PIN, VL53_SCL_PIN);
  Wire.begin();
  tof.setTimeout(500);
  if (tof.init()) {
    tof.setDistanceMode(VL53L1X::Long);
    tof.setMeasurementTimingBudget(50000);  // 50 ms
    tof.startContinuous(50);
    tof_ok = true;
  }

  // 1 peripheral connection (laptop or peer central role) + 1 central
  // connection (used to subscribe to the other board's distance).
  Bluefruit.begin(1, 1);
  Bluefruit.setName(DEVICE_NAME);
  Bluefruit.setTxPower(4);   // 4 dBm — bench-range, plenty for a few meters

  distanceService.begin();

  distanceChar.setProperties(CHR_PROPS_READ | CHR_PROPS_NOTIFY);
  distanceChar.setPermission(SECMODE_OPEN, SECMODE_NO_ACCESS);
  distanceChar.setFixedLen(4);
  distanceChar.begin();
  int32_t initial = DISTANCE_TIMEOUT_MM;
  distanceChar.write((const uint8_t*)&initial, sizeof(initial));

  // Central-role setup: discover the same service on the other board and
  // subscribe to its distance characteristic via notifications.
  remoteService.begin();
  remoteChar.setNotifyCallback(central_notify_callback);
  remoteChar.begin();

  Bluefruit.Central.setConnectCallback(central_connect_callback);
  Bluefruit.Central.setDisconnectCallback(central_disconnect_callback);

  Bluefruit.Scanner.setRxCallback(central_scan_callback);
  Bluefruit.Scanner.restartOnDisconnect(true);
  Bluefruit.Scanner.filterUuid(remoteService.uuid);
  Bluefruit.Scanner.setInterval(160, 80);   // 100 ms interval, 50 ms window
  Bluefruit.Scanner.useActiveScan(true);
  Bluefruit.Scanner.start(0);               // 0 = no timeout, scan forever

  start_advertising();

  Serial.print("hcsr04_ble_peripheral — PROX-BENCH-003 node ");
  Serial.println(NODE_ID);
  Serial.print("# VL53L1X (008/031): ");
  Serial.println(tof_ok ? "OK" : "not found at 0x29 — logging -1");
  Serial.println("t_ms,echo_22_us,dist_22_mm,echo_24_us,dist_24_mm,remote_dist_mm,remote_connected,vl53_mm");
}

void loop() {
  // Re-assert GPIO pin states (safety guard)
  NRF_QSPI->ENABLE = 0;
  NRF_QSPI->PSEL.CSN = 0xFFFFFFFF;
  NRF_QSPI->PSEL.SCK = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO0 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO1 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO2 = 0xFFFFFFFF;
  NRF_QSPI->PSEL.IO3 = 0xFFFFFFFF;

  nrf_gpio_cfg(NRF_GPIO_PIN_MAP(0, 17), NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_set(NRF_GPIO_PIN_MAP(0, 17));
  uint32_t immediate_out = (NRF_P0->OUT >> 17) & 1;

  nrf_gpio_cfg(NRF_GPIO_PIN_MAP(0, 24), NRF_GPIO_PIN_DIR_OUTPUT, NRF_GPIO_PIN_INPUT_DISCONNECT, NRF_GPIO_PIN_NOPULL, NRF_GPIO_PIN_H0H1, NRF_GPIO_PIN_NOSENSE);
  nrf_gpio_pin_clear(NRF_GPIO_PIN_MAP(0, 24));

  unsigned long echo_22_us = 0;
  int32_t dist_22_mm = read_distance_mm(ECHO_PIN_22, &echo_22_us);

  unsigned long echo_24_us = 0;
  int32_t dist_24_mm = DISTANCE_TIMEOUT_MM;

  int32_t distance_mm = DISTANCE_TIMEOUT_MM;
  if (dist_22_mm != DISTANCE_TIMEOUT_MM) {
    distance_mm = dist_22_mm;
  }

  // Snapshot the peer state once per cycle. Used by both the matched-distance
  // trigger below and the serial output further down to avoid torn reads on
  // the volatile globals updated by the BLE notify callback.
  int32_t remote_snapshot = remote_distance_mm;
  bool    remote_conn_snapshot = remote_connected;

  // Stage 2 trigger: matched-distance condition. Fires only when this board's
  // local reading is in range AND the peer board is connected AND the peer's
  // most recent reading agrees within MATCH_TOLERANCE_MM. Either side alone
  // (in-range without a peer match, or peer match without local in-range)
  // does not trigger.
  bool local_valid  = (distance_mm != DISTANCE_TIMEOUT_MM);
  bool remote_valid = (remote_snapshot != DISTANCE_TIMEOUT_MM);
  bool in_range     = local_valid && (distance_mm <= TARGET_DISTANCE_MM);

  int32_t diff = distance_mm - remote_snapshot;
  if (diff < 0) diff = -diff;
  bool match = remote_valid && remote_conn_snapshot && (diff <= MATCH_TOLERANCE_MM);

  if (in_range && match) {
    for (size_t i = 0; i < NUM_BUZZER_PINS; i++) {
      nrf_gpio_pin_set(BUZZER_PINS[i]);
    }
  } else {
    for (size_t i = 0; i < NUM_BUZZER_PINS; i++) {
      nrf_gpio_pin_clear(BUZZER_PINS[i]);
    }
  }

  // Write characteristic value (little-endian int32 mm) and notify any
  // subscriber. The peer board's central role uses this to update its own
  // remote_distance_mm.
  uint8_t payload[4];
  payload[0] = (uint8_t)(distance_mm & 0xFF);
  payload[1] = (uint8_t)((distance_mm >> 8) & 0xFF);
  payload[2] = (uint8_t)((distance_mm >> 16) & 0xFF);
  payload[3] = (uint8_t)((distance_mm >> 24) & 0xFF);
  distanceChar.write(payload, sizeof(payload));
  if (Bluefruit.connected()) {
    distanceChar.notify(payload, sizeof(payload));
  }

  // VL53L1X read (logged only). Guarded by tof_ok so a missing/removed sensor
  // never blocks the loop on a hung TWI transaction.
  int32_t vl53_mm = DISTANCE_TIMEOUT_MM;
  if (tof_ok && tof.dataReady()) {
    vl53_mm = (int32_t)tof.read(false);
    if (tof.ranging_data.range_status != VL53L1X::RangeValid) {
      vl53_mm = DISTANCE_TIMEOUT_MM;
    }
  }

  Serial.print(millis());
  Serial.print(",");
  Serial.print(echo_22_us);
  Serial.print(",");
  Serial.print(dist_22_mm);
  Serial.print(",");
  Serial.print(echo_24_us);
  Serial.print(",");
  Serial.print(dist_24_mm);
  Serial.print(",");
  Serial.print(remote_snapshot);
  Serial.print(",");
  Serial.print(remote_conn_snapshot ? 1 : 0);
  Serial.print(",");
  Serial.println(vl53_mm);

  delay(80);
}
