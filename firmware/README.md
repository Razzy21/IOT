# Firmware – ESP32-S3 Fall Monitor (node01)

Reads the MPU6050 over I2C, computes acceleration magnitude in g, and shows it on the SSD1306 OLED.

## Hardware

| Part | Notes |
|---|---|
| ESP32-S3 (NeuroBoard S3, ESP32-S3-WROOM-1) | Powered over USB-C |
| MPU6050 | I2C address 0x68 |
| SSD1306 OLED 128×64 | I2C address 0x3C |

## Pin map

| Signal | ESP32-S3 | MPU6050 | OLED |
|---|---|---|---|
| 3.3 V | 3V3 | VCC | VCC |
| Ground | GND | GND | GND |
| SDA | GPIO 8 | SDA | SDA |
| SCL | GPIO 9 | SCL | SCL |

MPU6050 pins INT, AD0, XDA and XCL are not connected.

## Arduino IDE settings

- Board: **ESP32S3 Dev Module**
- USB CDC On Boot: **Enabled**
- Serial Monitor: **115200 baud**
- ESP32 core: 4.0.0

## Libraries

| Library | Version |
|---|---|
| Adafruit MPU6050 | x.x.x |
| Adafruit SSD1306 | x.x.x |
| Adafruit GFX | x.x.x |
| Adafruit Unified Sensor | x.x.x |

Fill in versions from Tools → Manage Libraries → Installed.

## Sketches

| File | Purpose |
|---|---|
| `i2c_scanner.ino` | Lists I2C addresses on the bus (expect 0x3C and 0x68) |
| `mpu_test.ino` | Reads MPU6050, computes magnitude in g, shows it on OLED |

## Sensor settings

- Accelerometer range: ±8 g
- Gyroscope range: ±500 °/s
- Low-pass filter: 21 Hz
- Sampling: ~50 Hz (20 ms loop)
- OLED refresh: every 200 ms

## Calibration

At startup the board must lie still for about 4 s. It averages 200 samples of the magnitude and computes a scale factor so the resting value reads 1.00 g. Check that it reads about 1.00 g both flat and on its side.

Limitation: a single scale factor corrects overall gain, not per-axis offsets.
