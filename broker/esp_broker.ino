#include <WiFi.h>
#include <PicoMQTT.h>
#include "secrets.h"

class Broker : public PicoMQTT::Server {
 protected:
  PicoMQTT::ConnectReturnCode auth(const char* client_id, const char* username,
                                   const char* password) override {
    if (username && password) {
      if (!strcmp(username, MQTT_USER_S) && !strcmp(password, MQTT_PASS_S)) return PicoMQTT::CRC_ACCEPTED;
      if (!strcmp(username, DASH_USER_S) && !strcmp(password, DASH_PASS_S)) return PicoMQTT::CRC_ACCEPTED;
    }
    Serial.printf("Rejected client %s\n", client_id);
    return PicoMQTT::CRC_BAD_USERNAME_OR_PASSWORD;
  }
};

Broker mqtt;
unsigned long lastWifiTry = 0;

void setup() {
  Serial.begin(115200);
  delay(500);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID_S, WIFI_PASS_S);
  Serial.print("Connecting to WiFi");
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.println();
  Serial.print("Broker IP: ");
  Serial.println(WiFi.localIP());

  mqtt.subscribe("#", [](const char* topic, const char* payload) {
    Serial.printf("%lu ms  %s  %s\n", millis(), topic, payload);
  });
  mqtt.begin();
  Serial.println("Broker running on port 1883");
}

void loop() {
  if (WiFi.status() != WL_CONNECTED && millis() - lastWifiTry > 10000) {
    lastWifiTry = millis();
    WiFi.disconnect();
    WiFi.begin(WIFI_SSID_S, WIFI_PASS_S);
  }
  mqtt.loop();
}