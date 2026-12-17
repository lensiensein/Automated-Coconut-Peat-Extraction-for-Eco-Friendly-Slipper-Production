/*
CoconutUI <-> Arduino relay communication
-------------------------------------------
Relay pins (ATmega):
  shredder   -> D8
  pump1      -> D6
  pump2      -> D2
  conveyor   -> D3
  servo door -> D9
  emergency stop -> D4 (normally-open contact to GND; closes when pressed)
  solenoid valve -> D13
  stove relay -> D5
  mixer relay -> D7
  fan relay (relay-board IN8) -> A1
  A4988 STEP -> D10
  A4988 DIR -> D11
  A4988 ENABLE -> D12

Serial protocol assumed by MainCode.py (arduino_serial.py):
  Python -> Arduino (single character + value):
    S{0/1} : shredder
    P{0/1} : pump1
    p{0/1} : pump2
    C{0/1} : conveyor
    D{0/1} : servo door
    V{0/1} : 5/2 solenoid valve
    H{0/1} : stove relay
    M{0/1} : mixer relay
    F{0/1} : fan relay
    K0/K1/K2 : stepper stop/clockwise/counter-clockwise
    ALL0   : stop all relays
    ESTOP  : latch emergency stop
    RESET  : clear the latch only when the physical button is released

  Arduino -> Python status lines (pin=value list), including relay states
  for pins 2, 3, 5, 6, 7, 8, 9, 10, 13, and 15.

Electrical notes:
- Use relay driver circuitry appropriate for your relay module.
- If your relay module is active-LOW, set ACTIVE_LOW=true.
*/

// -------------------- CONFIG --------------------
// #include <Servo.h> // Uncomment when Servo library is available in Arduino IDE


const bool ACTIVE_LOW = false;          // true if HIGH means relay OFF

const unsigned long STATUS_INTERVAL_MS = 150;

// Servo reliability:
// When running without a Servo library (or with an incompatible board core),
// servo pulses can be unreliable. Also, the servo pin must NOT be driven via
// digitalWrite() as a relay output.
const int SERVO_MIN_PULSE_US = 500;   // typical 0 deg
const int SERVO_MAX_PULSE_US = 2500;  // typical 180 deg

// Pins

const int PIN_SHREDDER   = 8;
const int PIN_PUMP2      = 2;
const int PIN_PUMP1      = 6;
const int PIN_CONVEYOR   = 3;
const int PIN_SERVO_DOOR = 9;
const int SERVO_SIGNAL_PIN = 9; // match your working servo test pin
const int PIN_ESTOP      = 4;
const int PIN_SOLENOID   = 13;
const int PIN_STOVE      = 5;
const int PIN_MIXER      = 7;
const int PIN_FAN        = A1;
const int PIN_STEPPER_STEP = 10;
const int PIN_STEPPER_DIR  = 11;
const int PIN_STEPPER_EN   = 12;
const unsigned long ESTOP_DEBOUNCE_MS = 30;
const unsigned long STEPPER_HALF_PERIOD_US = 1250;


// Servo setup
// If your board doesn't provide Servo.h, install the Arduino Servo library.
#include <Servo.h>

// D9 (Arduino pin 9) drives the servo signal
Servo servoDoor;


const int SERVO_0_DEG  = 90;
const int SERVO_90_DEG = 0;


// State (logical 0/1)
bool st_shredder  = false;
bool st_pump1     = false;
bool st_pump2     = false;
bool st_conveyor  = false;
bool st_solenoid  = false;
bool st_stove     = false;
bool st_mixer     = false;
bool st_fan       = false;
bool st_stepper   = false;
bool stepperClockwise = true;
// Keep a logical flag so Python UI can show ON/OFF even though we drive a servo.
bool st_servo_door = false;
bool emergencyStopped = false;
int estopLastReading = HIGH;
int estopStableState = HIGH;
unsigned long estopLastChangeMs = 0;

unsigned long servoPulseUntilMs = 0;
unsigned long stepperLastStepUs = 0;

// -------------------- HELPERS --------------------
void writeRelay(int pin, bool logicalOn) {
  // logicalOn: 1=true, 0=false
  bool level = logicalOn;
  if (ACTIVE_LOW) level = !level;
  digitalWrite(pin, level ? HIGH : LOW);
}

void setRelayByChar(char c, bool on) {
  if (emergencyStopped && on) return;

  switch (c) {
    case 'S': st_shredder  = on; writeRelay(PIN_SHREDDER,   st_shredder);  break;
    case 'P': st_pump1     = on; writeRelay(PIN_PUMP1,      st_pump1);     break;
    case 'p': st_pump2     = on; writeRelay(PIN_PUMP2,      st_pump2);     break;
    case 'C': st_conveyor  = on; writeRelay(PIN_CONVEYOR,   st_conveyor);  break;
    case 'V': st_solenoid  = on; writeRelay(PIN_SOLENOID,   st_solenoid);  break;
    case 'H': st_stove     = on; writeRelay(PIN_STOVE,      st_stove);     break;
    case 'M': st_mixer     = on; writeRelay(PIN_MIXER,      st_mixer);     break;
    case 'F': st_fan       = on; writeRelay(PIN_FAN,       st_fan);    break;
    case 'D':
      // 'D1' = run servo door pulse to 90deg
      // 'D0' = cancel and return to 0deg
      st_servo_door = on;

      // Debug: confirm Python->Arduino command arrival
      Serial.print("SERVO CMD ");
      Serial.print(on ? "D1(ON)" : "D0(OFF)");
      Serial.print(" | millis=");
      Serial.println(millis());

      if (on) {
        servoDoor.write(SERVO_90_DEG);

        // The Python pulse duration is ~1s; keep Arduino side robust.
        // If Python turns it off early, we handle D0 in command parser.
        servoPulseUntilMs = millis() + 2000; // safe upper bound
      } else {
        servoPulseUntilMs = 0;
        servoDoor.write(SERVO_0_DEG);
      }
      break;
    default: break;
  }
}

void setStepper(char v) {
  if (emergencyStopped && v != '0') return;

  if (v == '0') {
    st_stepper = false;
    digitalWrite(PIN_STEPPER_EN, HIGH);
    return;
  }

  stepperClockwise = (v == '1');
  digitalWrite(PIN_STEPPER_DIR, stepperClockwise ? HIGH : LOW);
  st_stepper = true;
  digitalWrite(PIN_STEPPER_EN, LOW);
  stepperLastStepUs = micros();
}

void runStepper() {
  if (!st_stepper) return;

  unsigned long now = micros();
  if (now - stepperLastStepUs >= STEPPER_HALF_PERIOD_US) {
    digitalWrite(PIN_STEPPER_STEP, HIGH);
    delayMicroseconds(3);
    digitalWrite(PIN_STEPPER_STEP, LOW);
    stepperLastStepUs = now;
  }
}

bool charToOn(char v) {
  return (v == '1');
}

void stopAll() {
  st_shredder = false;
  st_pump1 = false;
  st_pump2 = false;
  st_conveyor = false;
  st_solenoid = false;
  st_stove = false;
  st_mixer = false;
  st_fan = false;
  st_servo_door = false;

  writeRelay(PIN_SHREDDER, st_shredder);
  writeRelay(PIN_PUMP1, st_pump1);
  writeRelay(PIN_PUMP2, st_pump2);
  writeRelay(PIN_CONVEYOR, st_conveyor);
  writeRelay(PIN_SOLENOID, st_solenoid);
  writeRelay(PIN_STOVE, st_stove);
  writeRelay(PIN_MIXER, st_mixer);
  writeRelay(PIN_FAN, st_fan);

  setStepper('0');

  servoPulseUntilMs = 0;
  servoDoor.write(SERVO_0_DEG);
}

void latchEmergencyStop() {
  if (emergencyStopped) return;

  emergencyStopped = true;
  stopAll();
  Serial.println("ESTOP");
}

void checkEmergencyStopButton() {
  int reading = digitalRead(PIN_ESTOP);
  if (reading != estopLastReading) {
    estopLastReading = reading;
    estopLastChangeMs = millis();
  }

  if (reading != estopStableState &&
      millis() - estopLastChangeMs >= ESTOP_DEBOUNCE_MS) {
    estopStableState = reading;
    // The normally-open button closes to GND when pressed (INPUT_PULLUP => LOW).
    if (estopStableState == LOW) latchEmergencyStop();
  }
}

String buildStatusLine() {
  // Output pin=value list in the pin set parsed by arduino_serial.py.
  int v2 = st_pump2 ? 1 : 0;
  int v3 = st_conveyor ? 1 : 0;
  int v6 = st_pump1 ? 1 : 0;     // pump1 is pin 6
  int v8 = st_shredder ? 1 : 0;
  int v9 = st_servo_door ? 1 : 0;
  int v5 = st_stove ? 1 : 0;
  int v7 = st_mixer ? 1 : 0;
  int v10 = st_stepper ? 1 : 0;
  int v13 = st_solenoid ? 1 : 0;
  int v15 = st_fan ? 1 : 0;

  String s;
  s.reserve(32);
  s += "5="; s += v5;
  s += ",7="; s += v7;
  s += ",2="; s += v2;
  s += ",3="; s += v3;
  s += ",6="; s += v6;
  s += ",8="; s += v8;
  s += ",9="; s += v9;
  s += ",10="; s += v10;
  s += ",13="; s += v13;
  s += ",15="; s += v15;
  return s;
}


// -------------------- SETUP/LOOP --------------------
unsigned long lastStatusMs = 0;

void setup() {
  Serial.begin(115200);
  Serial.setTimeout(20);
  // debug: prove sketch is running
  Serial.println("BOOT OK");

  // IMPORTANT: attach the servo before any write()
  // Use the same pin as your working standalone servo test.
  servoDoor.attach(SERVO_SIGNAL_PIN);



  pinMode(PIN_SHREDDER, OUTPUT);
  pinMode(PIN_PUMP1, OUTPUT);
  pinMode(PIN_PUMP2, OUTPUT);
  pinMode(PIN_CONVEYOR, OUTPUT);
  pinMode(PIN_SOLENOID, OUTPUT);
  pinMode(PIN_STOVE, OUTPUT);
  pinMode(PIN_MIXER, OUTPUT);
  pinMode(PIN_FAN, OUTPUT);
  pinMode(PIN_STEPPER_STEP, OUTPUT);
  pinMode(PIN_STEPPER_DIR, OUTPUT);
  pinMode(PIN_STEPPER_EN, OUTPUT);
  pinMode(PIN_ESTOP, INPUT_PULLUP);
  // Idle is HIGH; a pressed button pulls the input LOW.
  estopLastChangeMs = millis();
  // Do NOT treat servo pin as relay output.
  // The Servo library will attach/toggle it as needed.
  // pinMode(PIN_SERVO_DOOR, OUTPUT);

  digitalWrite(PIN_STEPPER_STEP, LOW);
  digitalWrite(PIN_STEPPER_DIR, LOW);
  digitalWrite(PIN_STEPPER_EN, HIGH);

  stopAll();
}

void loop() {
  checkEmergencyStopButton();

  // Handle commands from Python.
  // Expected:
  //   ALL0\n
  //   [S/P/p/C/D/V/H/M/F][0/1]\n
  if (Serial.available() > 0) {
    String line = Serial.readStringUntil('\n');
    line.trim();
    if (line == "ESTOP") {
      latchEmergencyStop();
    } else if (line == "RESET") {
      if (digitalRead(PIN_ESTOP) == HIGH && estopStableState == HIGH) {
        emergencyStopped = false;
        stopAll();
        Serial.println("RESET_OK");
      } else {
        Serial.println("RESET_BLOCKED");
      }
    } else if (line.startsWith("ALL")) {
      stopAll();
    } else if (line.length() >= 2) {
      char c = line.charAt(0);
      char v = line.charAt(1);
      if (c == 'K') {
        setStepper(v);
      } else {
        bool on = charToOn(v);
        setRelayByChar(c, on);
      }
    }
  }

  checkEmergencyStopButton();
  runStepper();

  // Periodic status push
  unsigned long now = millis();


  if (now - lastStatusMs >= STATUS_INTERVAL_MS) {
    lastStatusMs = now;
    Serial.println(buildStatusLine());
  }
}
