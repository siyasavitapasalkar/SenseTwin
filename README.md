# Toolbox Digital Shadow & Digital Twin Monitoring System

An ESP32-based, multi-sensor IoT monitoring prototype that creates a live digital representation of a physical toolbox. The system collects environmental and physical-state readings, evaluates sensor-data validity and trust, correlates sensor changes, records events, and presents the results in a Streamlit dashboard.

> **Current implementation:** This repository documents the working toolbox prototype and its experiments. A jewellery box or portable locker is a proposed future application; the current hardware has been tested as a toolbox prototype, not as a finished jewellery-security product.

## Project at a glance

- **Controller:** ESP32 DevKit V1
- **Sensors:** DHT22, Hall-effect sensor, MPU6050, IR obstacle sensor
- **Transport:** USB serial, JSON records, 115200 baud
- **Processing:** Python
- **Dashboard:** Streamlit, Plotly and pandas
- **Data files:** JSON state/profile/trust files and CSV history/event logs

## Problem statement

Ordinary storage enclosures do not inherently provide continuous visibility into their environmental conditions, access state or physical disturbance. This prototype explores how low-cost IoT sensors can monitor these conditions and how software can combine the readings into a more useful digital view of the enclosure. It also evaluates incoming sensor readings instead of treating every reading as automatically trustworthy.

## Objectives

1. Acquire environmental and physical-state data from multiple sensors using an ESP32.
2. Transmit structured sensor records to a Python application over serial communication.
3. Maintain a digital representation of the latest observed toolbox state and its history.
4. Build an observed sensor reference profile from calibration/experimental data.
5. Evaluate sensor reading validity and trust using the implemented adaptive-trust logic.
6. Analyse related changes across sensors using cross-sensor correlation.
7. Visualize live state, trust information, events and historical data in a dashboard.

## Hardware components

| Component | Role in this prototype |
|---|---|
| ESP32 DevKit V1 | Reads sensors and sends JSON records over USB serial |
| DHT22 | Measures temperature and relative humidity |
| Hall-effect sensor | Detects changes in the local magnetic field (digital and analog outputs are read) |
| MPU6050 | Measures acceleration and angular velocity for movement/orientation observations |
| IR obstacle sensor | Detects the lid/obstacle state according to the installed sensor geometry |

### Firmware pin configuration

The included firmware `firmware/CP_TESTING_JSON_IR26.ino` defines these pins:

| Signal | ESP32 pin |
|---|---:|
| DHT22 data | GPIO 4 |
| Hall analog output | GPIO 34 |
| Hall digital output | GPIO 27 |
| IR sensor output | GPIO 26 |
| MPU6050 SDA | GPIO 21 |
| MPU6050 SCL | GPIO 22 |

The DHT22 firmware uses the Arduino `DHT` library (Adafruit DHT Sensor Library). `Wire` is part of the Arduino-ESP32 core. Check your actual wiring and sensor module specifications before powering the circuit.

## Software architecture

```text
DHT22 ─────────┐
Hall sensor ───┤
MPU6050 ───────┼──> ESP32 ──USB Serial / JSON──> Python Digital Shadow
IR sensor ─────┘                                  │
                                                 ├── current_state.json
                                                 ├── live_data.csv
                                                 └── event_log.csv
                                                       │
                    sensor_identity_profile.json <─────┤
                                                       ├── Adaptive Sensor Trust
                                                       │      └── trust_scores.json
                                                       ├── Cross-Sensor Correlation
                                                       │      ├── correlation_state.json
                                                       │      └── correlation_events.csv
                                                       └── Streamlit Dashboard
```

### Main Python modules

| File | Responsibility |
|---|---|
| `digital_shadow_IR.py` | Reads serial JSON data, validates records, updates current state and appends live/event records |
| `sensor_identity_profile_IR.py` | Builds an observed reference profile from the included calibration/experimental CSV files |
| `adaptive_sensor_trust_IR.py` | Evaluates current sensor data against validity and reference checks; writes trust scores |
| `cross_sensor_correlation_IR.py` | Analyses related sensor-state changes and writes correlation state/events |
| `dashboard_IR_redesigned.py` | Displays current state, sensor trust, correlation, events and historical analytics |

## Repository contents

```text
smart-jewellery-box-iot/
├── README.md
├── requirements.txt
├── .gitignore
├── firmware/
│   └── CP_TESTING_JSON_IR26.ino
├── docs/
├── assets/
├── digital_shadow_IR.py
├── sensor_identity_profile_IR.py
├── adaptive_sensor_trust_IR.py
├── cross_sensor_correlation_IR.py
├── dashboard_IR_redesigned.py
├── sensor_identity_profile.json
├── hall_*_*.csv / mpu_*_*.csv
└── toolbox_sensor_data_IR.csv
```

The calibration and experimental CSV files are included because the sensor-profile generator reads them by filename from the project root. Runtime logs and live-state files are generated locally and are excluded from Git by `.gitignore`.

## Setup

### 1. Requirements

- Python 3.10 or later recommended
- Arduino IDE with ESP32 board support
- ESP32 DevKit V1 and the sensors listed above
- USB data cable

### 2. Clone the repository

```bash
git clone https://github.com/<your-username>/smart-jewellery-box-iot.git
cd smart-jewellery-box-iot
```

### 3. Create a virtual environment and install Python packages

Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

macOS/Linux:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 4. Upload ESP32 firmware

1. Open `firmware/CP_TESTING_JSON_IR26.ino` in Arduino IDE.
2. Install the Adafruit DHT Sensor Library if it is not already installed.
3. Select the correct ESP32 board and serial port.
4. Upload the firmware.
5. Close Arduino Serial Monitor/Plotter before starting the Python serial reader, because the reader needs exclusive access to the port.

### 5. Configure the serial port

Open `digital_shadow_IR.py` and change `PORT = "COM6"` to the serial port assigned to your ESP32 (for example, `COM3` on Windows or `/dev/ttyUSB0` on some Linux systems). The baud rate is configured as `115200` in the script and firmware.

### 6. Generate/update the observed sensor profile

Run this once when setting up the project or after changing the sensor setup/calibration data:

```bash
python sensor_identity_profile_IR.py
```

This generates `sensor_identity_profile.json`. The included profile is a reference output from the supplied experimental data; regenerate it when appropriate for your own hardware and calibration observations.

## Run the system

Open separate terminals in the repository root, activate the same virtual environment in each, and run the processes in this order:

**Terminal 1 — Digital Shadow / serial reader**

```bash
python digital_shadow_IR.py
```

**Terminal 2 — Adaptive Sensor Trust**

```bash
python adaptive_sensor_trust_IR.py
```

**Terminal 3 — Cross-Sensor Correlation**

```bash
python cross_sensor_correlation_IR.py
```

**Terminal 4 — Dashboard**

```bash
streamlit run dashboard_IR_redesigned.py
```

Keep the terminals running while monitoring. Stop each process with `Ctrl+C`. The dashboard reads the JSON/CSV files generated by the other processes.

## Sensor interpretation note

The IR sensor's `0`/`1` interpretation depends on the physical orientation and module output logic. In the tested setup documented by the project team, `0` represented an object detected / lid closed and `1` represented no object detected / lid open. Re-check this mapping if the sensor is repositioned or replaced.

## What this prototype demonstrates

- Multi-sensor data acquisition using an ESP32.
- Serial JSON communication between embedded hardware and Python.
- Live digital-state updates and historical event logging.
- Reference-profile generation from experimental observations.
- Rule/validity-based sensor trust evaluation.
- Cross-sensor event correlation.
- Local dashboard visualization and analytics.

## Limitations

- This is a prototype tested with a toolbox setup, not a certified security product.
- The current implementation does not identify the person opening the enclosure, physically prevent access, or guarantee theft detection.
- The current implementation does not send cloud/mobile notifications or provide GPS tracking.
- The sensor reference profile is based on observed experimental behaviour; it is not cryptographic device authentication or traceable laboratory calibration.
- The project does not currently include a trained model that predicts equipment failure or forecasts a failure time. It provides monitoring, event analysis and a foundation for future predictive-maintenance work.
- A full industrial Digital Twin with validated simulation and bidirectional control is outside the scope of this prototype.

## Proposed application and future work

The architecture could be adapted to a jewellery box or portable locker for monitoring lid state, movement, magnetic changes and storage conditions. This is a proposed application; the current repository documents the toolbox prototype. Potential future additions include authenticated access, tamper-resistant enclosure design, low-power battery operation, secure wireless communication, remote notifications, GPS (where practical), and testing with a purpose-built enclosure.

## Contributors

Add the project contributors' GitHub usernames here before publishing.

## Acknowledgements

Developed as an academic Internet of Things project.
