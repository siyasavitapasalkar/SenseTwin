# Hardware setup notes

This repository contains the ESP32 firmware pin definitions in `firmware/CP_TESTING_JSON_IR26.ino`.

| Sensor / signal | ESP32 connection in firmware |
|---|---:|
| DHT22 data | GPIO 4 |
| Hall sensor analog output | GPIO 34 |
| Hall sensor digital output | GPIO 27 |
| IR obstacle sensor output | GPIO 26 |
| MPU6050 SDA | GPIO 21 |
| MPU6050 SCL | GPIO 22 |
| Shared ground | GND |

Use a common ground. Confirm module voltage requirements and ESP32 input limits before connecting anything. The firmware uses I2C for the MPU6050 and reads the DHT22 through the Adafruit DHT library.

The project was tested using the team's toolbox arrangement. Sensor orientation and the IR open/closed interpretation may change if the physical arrangement changes.
