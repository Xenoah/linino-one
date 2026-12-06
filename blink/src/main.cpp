#include <Arduino.h>

// Linino ONE: blink the on-board LED (D13) and report over USB serial
unsigned long count = 0;

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  Serial.begin(115200);
}

void loop() {
  digitalWrite(LED_BUILTIN, HIGH);
  delay(500);
  digitalWrite(LED_BUILTIN, LOW);
  delay(500);
  Serial.print("blink ");
  Serial.println(++count);
}
