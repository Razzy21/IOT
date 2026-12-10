#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Wire.h>
#include <WiFi.h>
#include <MQTT.h>
#include <Preferences.h>
#include "secrets.h"   // WIFI_SSID_S and WIFI_PASS_S (not committed to GitHub)

// ---------- Network ----------
const char* WIFI_SSID = WIFI_SSID_S;
const char* WIFI_PASS = WIFI_PASS_S;
const char* MQTT_HOST = "172.20.10.9";   // ESP32 broker (board #2)
const int   MQTT_PORT = 1883;

const char* T_TELEMETRY = "iot/fall/node01/telemetry";
const char* T_EVENT     = "iot/fall/node01/event";
const char* T_STATUS    = "iot/fall/node01/status";

// ---------- Detection settings (tune these on Day 3) ----------
const float IMPACT_G        = 2.5;    // impact threshold
const unsigned long IMPACT_MS  = 300;   // time to capture the peak after impact
const unsigned long SETTLE_MS  = 500;   // ignore bounce right after impact
const unsigned long VERIFY_MS  = 2000;  // stillness check window
const float STILL_G         = 0.3;    // max average |amag - 1| to count as still
const unsigned long COOLDOWN_MS = 10000;
const char* ALGO_VERSION    = "baseline-1";

// ---------- Objects ----------
Adafruit_MPU6050 mpu;
Adafruit_SSD1306 display(128, 64, &Wire, -1);
WiFiClient net;
MQTTClient mqtt(512);
Preferences prefs;

// ---------- State ----------
enum State { NORMAL, CANDIDATE, VERIFY, ALERT };
State state = NORMAL;
const char* stateName(State s) {
  switch (s) {
    case NORMAL:    return "NORMAL";
    case CANDIDATE: return "CANDIDATE";
    case VERIFY:    return "VERIFY";
    default:        return "ALERT";
  }
}

unsigned long stateStart = 0;
float peakG = 0, gyroPeakDps = 0;
float motionSum = 0; int motionCount = 0;
float postMotionG = 0;

unsigned long eventCounter = 0;
bool eventPending = false;
char eventMsg[400];

unsigned long lastOled = 0, lastWifiTry = 0, lastMqttTry = 0, lastTelemetry = 0;
unsigned long seq = 0;
float scale = 1.0;
float amag = 1.0;

void setState(State s) {
  state = s;
  stateStart = millis();
  Serial.print("State -> ");
  Serial.println(stateName(s));
}

void buildEvent() {
  eventCounter++;
  prefs.putULong("evt", eventCounter);   // survives reboot
  snprintf(eventMsg, sizeof(eventMsg),
    "{\"schema_version\":1,\"device_id\":\"node01\",\"event_id\":\"node01-%06lu\","
    "\"device_uptime_ms\":%lu,\"state\":\"ALERT\",\"accel_peak_g\":%.2f,"
    "\"post_impact_motion_g\":%.2f,\"gyro_peak_dps\":%.1f,\"algorithm_version\":\"%s\"}",
    eventCounter, millis(), peakG, postMotionG, gyroPeakDps, ALGO_VERSION);
  eventPending = true;   // sent as soon as MQTT is connected
  Serial.println(eventMsg);
}

void setup(void) {
  Serial.begin(115200);
  Wire.begin(8, 9);

  prefs.begin("fall", false);
  eventCounter = prefs.getULong("evt", 0);

  if (!mpu.begin()) { Serial.println("MPU not found"); while (1) delay(10); }
  mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
  mpu.setGyroRange(MPU6050_RANGE_500_DEG);
  mpu.setFilterBandwidth(MPU6050_BAND_94_HZ);   // wider than 21 Hz so impact peaks are not smoothed away

  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) { Serial.println("OLED not found"); while (1) delay(10); }
  display.setTextColor(SSD1306_WHITE);
  display.setTextSize(1);

  // Calibration
  display.clearDisplay();
  display.setCursor(0, 0);
  display.println("Calibrating...");
  display.println("Keep still");
  display.display();
  float sum = 0;
  for (int i = 0; i < 200; i++) {
    sensors_event_t a, g, t;
    mpu.getEvent(&a, &g, &t);
    float x = a.acceleration.x, y = a.acceleration.y, z = a.acceleration.z;
    sum += sqrt(x * x + y * y + z * z) / 9.81;
    delay(20);
  }
  scale = 1.0 / (sum / 200);

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);

  mqtt.begin(MQTT_HOST, MQTT_PORT, net);
  mqtt.setWill(T_STATUS, "offline", true, 1);
  mqtt.setKeepAlive(10);
}

void maintainNetwork() {
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastWifiTry > 10000) {
      lastWifiTry = millis();
      Serial.println("WiFi: retrying...");
      WiFi.disconnect();
      WiFi.begin(WIFI_SSID, WIFI_PASS);
    }
    return;
  }
  if (!mqtt.connected() && millis() - lastMqttTry > 3000) {
    lastMqttTry = millis();
    Serial.println("MQTT: connecting...");
    if (mqtt.connect("node01", MQTT_USER_S, MQTT_PASS_S)) {
      Serial.println("MQTT connected");
      mqtt.publish(T_STATUS, "online", true, 1);
    }
  }
}

void updateDetection(float gyroDps) {
  unsigned long t = millis() - stateStart;

  switch (state) {
    case NORMAL:
      if (amag > IMPACT_G) {
        peakG = amag;
        gyroPeakDps = gyroDps;
        setState(CANDIDATE);
      }
      break;

    case CANDIDATE:   // capture the peak of the impact
      if (amag > peakG) peakG = amag;
      if (gyroDps > gyroPeakDps) gyroPeakDps = gyroDps;
      if (t >= IMPACT_MS) {
        motionSum = 0; motionCount = 0;
        setState(VERIFY);
      }
      break;

    case VERIFY:      // after settling, is the device still?
      if (t >= SETTLE_MS) {
        motionSum += fabs(amag - 1.0);
        motionCount++;
      }
      if (t >= SETTLE_MS + VERIFY_MS) {
        postMotionG = motionCount ? motionSum / motionCount : 99;
        if (postMotionG < STILL_G) {
          setState(ALERT);
          buildEvent();
        } else {
          Serial.println("Rejected: still moving");
          setState(NORMAL);
        }
      }
      break;

    case ALERT:       // cooldown
      if (t >= COOLDOWN_MS) setState(NORMAL);
      break;
  }
}

void loop() {
  mqtt.loop();
  maintainNetwork();

  sensors_event_t a, g, temp;
  mpu.getEvent(&a, &g, &temp);
  float ax = a.acceleration.x, ay = a.acceleration.y, az = a.acceleration.z;
  amag = sqrt(ax * ax + ay * ay + az * az) / 9.81 * scale;
  float gx = g.gyro.x, gy = g.gyro.y, gz = g.gyro.z;
  float gyroDps = sqrt(gx * gx + gy * gy + gz * gz) * 57.2958;

  updateDetection(gyroDps);

  // Send event (QoS 1) once connected
  if (eventPending && mqtt.connected()) {
    if (mqtt.publish(T_EVENT, eventMsg, false, 1)) {
      eventPending = false;
      Serial.println("Event sent");
    }
  }

  // Telemetry every 500 ms, QoS 0
  if (millis() - lastTelemetry >= 500) {
    lastTelemetry = millis();
    if (mqtt.connected()) {
      char msg[160];
      snprintf(msg, sizeof(msg),
        "{\"device_id\":\"node01\",\"seq\":%lu,\"uptime_ms\":%lu,\"accel_g\":%.2f,\"state\":\"%s\"}",
        seq++, millis(), amag, stateName(state));
      mqtt.publish(T_TELEMETRY, msg, false, 0);
    }
  }

  // OLED every 200 ms
  if (millis() - lastOled >= 200) {
    lastOled = millis();
    display.clearDisplay();
    display.setCursor(0, 0);
    display.println("FALL MONITOR / node01");
    display.setCursor(0, 16);
    if (state == ALERT) {
      display.print("Peak: ");
      display.print(peakG, 2);
      display.println(" g");
      display.setCursor(0, 32);
      display.println("POSSIBLE FALL");
    } else {
      display.print("Accel: ");
      display.print(amag, 2);
      display.println(" g");
      display.setCursor(0, 32);
      display.print("State: ");
      display.println(stateName(state));
    }
    display.setCursor(0, 48);
    if (WiFi.status() != WL_CONNECTED) display.print("WiFi: connecting");
    else if (mqtt.connected())         display.print("MQTT: CONNECTED");
    else                               display.print("MQTT: PENDING");
    display.display();
  }

  delay(20);
}