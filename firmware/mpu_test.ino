#include <Adafruit_MPU6050.h>
#include <Adafruit_Sensor.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Wire.h>

Adafruit_MPU6050 mpu;
Adafruit_SSD1306 display(128, 64, &Wire, -1);

unsigned long lastOled = 0;
float scale = 1.0;

void setup(void) {
  Serial.begin(115200);
  Wire.begin(8, 9);   // ESP32-S3: SDA=8, SCL=9

  if (!mpu.begin()) {
    Serial.println("Failed to find MPU6050 chip");
    while (1) delay(10);
  }
  mpu.setAccelerometerRange(MPU6050_RANGE_8_G);
  mpu.setGyroRange(MPU6050_RANGE_500_DEG);
  mpu.setFilterBandwidth(MPU6050_BAND_21_HZ);

  if (!display.begin(SSD1306_SWITCHCAPVCC, 0x3C)) {
    Serial.println("OLED not found");
    while (1) delay(10);
  }
  display.setTextColor(SSD1306_WHITE);

  // Calibration: keep the board still for 4 s
  display.clearDisplay();
  display.setTextSize(1);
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
  Serial.print("Calibration scale: ");
  Serial.println(scale, 4);
}

void loop() {
  sensors_event_t a, g, temp;
  mpu.getEvent(&a, &g, &temp);

  float ax = a.acceleration.x;
  float ay = a.acceleration.y;
  float az = a.acceleration.z;
  float amag = sqrt(ax * ax + ay * ay + az * az) / 9.81 * scale;

  Serial.print("amag:");
  Serial.println(amag, 2);

  // Update OLED every 200 ms
  if (millis() - lastOled >= 200) {
    lastOled = millis();
    display.clearDisplay();
    display.setCursor(0, 0);
    display.println("FALL MONITOR / node01");
    display.setCursor(0, 20);
    display.print("Accel: ");
    display.print(amag, 2);
    display.println(" g");
    display.setCursor(0, 40);
    display.println("State: NORMAL");
    display.display();
  }

  delay(20);   // ~50 Hz
}