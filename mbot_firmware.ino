#include <MeMCore.h>

MeDCMotor motorL(M1);
MeDCMotor motorR(M2);
MeUltrasonicSensor ultra(PORT_3); // Napomena: na reviziji hardvera proveriti/remapirati na A3 (const int ULTRA_PIN = A3)

unsigned long lastCmdTime = 0;
const unsigned long WATCHDOG_MS = 500;
const uint8_t SPEED = 150;

void stopMotors() {
  motorL.run(0);
  motorR.run(0);
}

void setup() {
  Serial.begin(115200);
  stopMotors();
}

void loop() {
  if (Serial.available() > 0) {
    char cmd = Serial.read();
    lastCmdTime = millis();

    switch (cmd) {
      case 'F': // Napred (M1 je na mBot-u invertovan)
        motorL.run(-SPEED);
        motorR.run(SPEED);
        break;
      case 'B': // Nazad
        motorL.run(SPEED);
        motorR.run(-SPEED);
        break;
      case 'L': // Levo u mestu
        motorL.run(SPEED);
        motorR.run(SPEED);
        break;
      case 'R': // Desno u mestu
        motorL.run(-SPEED);
        motorR.run(-SPEED);
        break;
      case 'S': // Stop
        stopMotors();
        break;
      case 'D': // Ocitaj distancu sa ultrazvuka (cm)
        Serial.print("DIST:");
        Serial.println(ultra.distanceCm());
        break;
    }
  }

  // Sigurnosni watchdog: gasi motore ako 500 ms nema nove komande
  if (millis() - lastCmdTime > WATCHDOG_MS) {
    stopMotors();
  }
}
