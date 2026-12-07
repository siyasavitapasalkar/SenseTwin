#include <Wire.h>
#include <DHT.h>

// ==========================================
// PIN CONFIGURATION (UNCHANGED)
// ==========================================

#define DHT_PIN 4
#define DHT_TYPE DHT22

#define HALL_AO 34
#define HALL_DO 27
#define IR_PIN 26

#define SDA_PIN 21
#define SCL_PIN 22
#define MPU_ADDR 0x68

DHT dht(DHT_PIN, DHT_TYPE);

bool mpuAvailable = false;
byte mpuID = 0xFF;
unsigned long sequenceNumber = 0;

// ==========================================
// MPU REGISTER FUNCTIONS
// ==========================================

byte readMPURegister(byte reg) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);

  if (Wire.endTransmission(false) != 0) {
    return 0xFF;
  }

  if (Wire.requestFrom(MPU_ADDR, (uint8_t)1) != 1) {
    return 0xFF;
  }

  return Wire.read();
}

bool writeMPURegister(byte reg, byte value) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool readMPUData(
  int16_t &ax, int16_t &ay, int16_t &az,
  int16_t &temp,
  int16_t &gx, int16_t &gy, int16_t &gz
) {
  Wire.beginTransmission(MPU_ADDR);
  Wire.write(0x3B);

  if (Wire.endTransmission(false) != 0) {
    return false;
  }

  if (Wire.requestFrom(MPU_ADDR, (uint8_t)14) != 14) {
    return false;
  }

  ax = ((int16_t)Wire.read() << 8) | Wire.read();
  ay = ((int16_t)Wire.read() << 8) | Wire.read();
  az = ((int16_t)Wire.read() << 8) | Wire.read();
  temp = ((int16_t)Wire.read() << 8) | Wire.read();
  gx = ((int16_t)Wire.read() << 8) | Wire.read();
  gy = ((int16_t)Wire.read() << 8) | Wire.read();
  gz = ((int16_t)Wire.read() << 8) | Wire.read();

  return true;
}

void initializeMPU() {
  mpuID = readMPURegister(0x75);

  if (mpuID != 0x68 && mpuID != 0x70) {
    mpuAvailable = false;
    return;
  }

  bool wake = writeMPURegister(0x6B, 0x00);
  delay(100);

  bool accel = writeMPURegister(0x1C, 0x00);
  bool gyro = writeMPURegister(0x1B, 0x00);

  mpuAvailable = wake && accel && gyro;
}

// Print a JSON number, or JSON null for an invalid reading.
void printJsonFloat(float value, bool valid, int decimals = 3) {
  if (valid && !isnan(value) && isfinite(value)) {
    Serial.print(value, decimals);
  } else {
    Serial.print("null");
  }
}

// ==========================================
// SETUP
// ==========================================

void setup() {
  Serial.begin(115200);
  delay(1000);

  dht.begin();

  pinMode(HALL_DO, INPUT);
  pinMode(IR_PIN, INPUT);
  analogReadResolution(12);
  analogSetPinAttenuation(HALL_AO, ADC_11db);

  // Keep the I2C configuration that successfully detected the sensor.
  pinMode(SDA_PIN, INPUT_PULLUP);
  pinMode(SCL_PIN, INPUT_PULLUP);
  Wire.begin(SDA_PIN, SCL_PIN);
  Wire.setClock(10000);

  delay(200);
  initializeMPU();

  // No startup/debug text: Serial output is JSON Lines for Python.
}

// ==========================================
// MAIN LOOP: ONE JSON OBJECT PER LINE
// ==========================================

void loop() {
  sequenceNumber++;

  // DHT22
  float humidity = dht.readHumidity();
  float temperature = dht.readTemperature();
  bool dhtValid = !isnan(humidity) && !isnan(temperature);

  // Hall sensor
  int hallDigital = digitalRead(HALL_DO);
  int hallAnalog = analogRead(HALL_AO);
  int irValue = digitalRead(IR_PIN);

  // MPU
  int16_t ax = 0, ay = 0, az = 0;
  int16_t tempRaw = 0, gx = 0, gy = 0, gz = 0;

  bool mpuReadValid = mpuAvailable &&
    readMPUData(ax, ay, az, tempRaw, gx, gy, gz);

  // JSON Lines record. Keep each record on exactly one line.
  Serial.print("{");

  Serial.print("\"device_id\":\"toolbox_01\",");
  Serial.print("\"seq\":");
  Serial.print(sequenceNumber);
  Serial.print(",");

  Serial.print("\"uptime_ms\":");
  Serial.print(millis());
  Serial.print(",");

  Serial.print("\"dht_status\":\"");
  Serial.print(dhtValid ? "ok" : "read_failed");
  Serial.print("\",");

  Serial.print("\"temperature_c\":");
  printJsonFloat(temperature, dhtValid, 2);
  Serial.print(",");

  Serial.print("\"humidity_pct\":");
  printJsonFloat(humidity, dhtValid, 2);
  Serial.print(",");

  Serial.print("\"hall_do\":");
  Serial.print(hallDigital);
  Serial.print(",");

  Serial.print("\"hall_ao\":");
  Serial.print(hallAnalog);
  Serial.print(",");

  Serial.print("\"ir_status\":\"ok\",");
  Serial.print("\"ir_value\":");
  Serial.print(irValue);
  Serial.print(",");

  Serial.print("\"mpu_status\":\"");
  if (!mpuAvailable) {
    Serial.print("unavailable");
  } else if (mpuReadValid) {
    Serial.print("ok");
  } else {
    Serial.print("read_failed");
  }
  Serial.print("\",");

  Serial.print("\"mpu_who_am_i\":");
  Serial.print(mpuID);
  Serial.print(",");

  Serial.print("\"accel_x_g\":");
  printJsonFloat(ax / 16384.0f, mpuReadValid);
  Serial.print(",");

  Serial.print("\"accel_y_g\":");
  printJsonFloat(ay / 16384.0f, mpuReadValid);
  Serial.print(",");

  Serial.print("\"accel_z_g\":");
  printJsonFloat(az / 16384.0f, mpuReadValid);
  Serial.print(",");

  Serial.print("\"gyro_x_dps\":");
  printJsonFloat(gx / 131.0f, mpuReadValid);
  Serial.print(",");

  Serial.print("\"gyro_y_dps\":");
  printJsonFloat(gy / 131.0f, mpuReadValid);
  Serial.print(",");

  Serial.print("\"gyro_z_dps\":");
  printJsonFloat(gz / 131.0f, mpuReadValid);

  Serial.println("}");

  delay(2500);
}
