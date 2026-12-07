import serial
import json
import csv
import os
import math
import time
import tempfile
from datetime import datetime

# =========================================================
# 1. CONFIGURATION
# =========================================================

PORT = "COM6"
BAUD_RATE = 115200
DEVICE_ID = "toolbox_01"

PROFILE_FILE = "sensor_identity_profile.json"
LIVE_DATA_FILE = "live_data.csv"
CURRENT_STATE_FILE = "current_state.json"
EVENT_LOG_FILE = "event_log.csv"

MOTION_THRESHOLD_DPS = 8.0       # Preliminary experimental threshold
HALL_CHANGE_THRESHOLD = 150     # Preliminary experimental threshold
EVENT_COOLDOWN_SECONDS = 5

DATA_FIELDS = [
    "pc_timestamp", "device_id", "seq", "uptime_ms",
    "dht_status", "temperature_c", "humidity_pct",
    "hall_do", "hall_ao", "ir_status", "ir_value", "lid_state", "mpu_status", "mpu_who_am_i",
    "accel_x_g", "accel_y_g", "accel_z_g",
    "gyro_x_dps", "gyro_y_dps", "gyro_z_dps",
    "motion_magnitude_dps", "motion_detected", "twin_state",
    "sensor_health", "movement_state", "magnetic_state"
]

EVENT_FIELDS = [
    "timestamp", "device_id", "event_type", "description", "value"
]


# =========================================================
# 2. VALIDATION
# =========================================================

def valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def valid_hall_analog(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and 0 <= value <= 4095
    )


def valid_ir_value(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value in (0, 1)
    )


def valid_ir_reading(data):
    return data.get("ir_status") == "ok" and valid_ir_value(data.get("ir_value"))


def valid_hall_digital(value):
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value in (0, 1)
    )


def valid_mpu_readings(data):
    fields = [
        "accel_x_g", "accel_y_g", "accel_z_g",
        "gyro_x_dps", "gyro_y_dps", "gyro_z_dps"
    ]
    return (
        data.get("mpu_status") == "ok"
        and all(valid_number(data.get(field)) for field in fields)
    )


def valid_dht_readings(data):
    temperature = data.get("temperature_c")
    humidity = data.get("humidity_pct")
    return (
        data.get("dht_status") == "ok"
        and valid_number(temperature)
        and -40 <= temperature <= 80
        and valid_number(humidity)
        and 0 <= humidity <= 100
    )


# =========================================================
# 3. LOAD CALIBRATION FROM IDENTITY PROFILE
# =========================================================

def load_calibration():
    if not os.path.exists(PROFILE_FILE):
        raise FileNotFoundError(
            f"{PROFILE_FILE} not found. Generate the identity profile first."
        )

    with open(PROFILE_FILE, "r", encoding="utf-8") as file:
        profile = json.load(file)

    try:
        sensors = profile["sensors"]
        baseline = sensors["MPU"]["stationary_baseline"]
        hall_stats = sensors["HALL"]["unmanipulated_reference"]

        calibration = {
            "gyro_bias_x": baseline["gyro_x_dps"]["mean"],
            "gyro_bias_y": baseline["gyro_y_dps"]["mean"],
            "gyro_bias_z": baseline["gyro_z_dps"]["mean"],
            "hall_reference": hall_stats["mean"]
        }
    except (KeyError, TypeError) as error:
        raise ValueError(
            "Identity profile is missing required calibration statistics."
        ) from error

    if not all(valid_number(v) for v in calibration.values()):
        raise ValueError("Identity profile contains invalid calibration values.")

    if not 0 <= calibration["hall_reference"] <= 4095:
        raise ValueError("Hall reference is outside the ESP32 ADC range.")

    print("\nCalibration loaded from identity profile:")
    for name, value in calibration.items():
        print(f"{name}: {value}")

    return calibration


# =========================================================
# 4. FILE INITIALIZATION AND STORAGE
# =========================================================

def initialize_csv(filename, fields):
    if not os.path.exists(filename) or os.path.getsize(filename) == 0:
        with open(filename, "w", newline="", encoding="utf-8") as file:
            csv.DictWriter(file, fieldnames=fields).writeheader()


def initialize_output_files():
    initialize_csv(LIVE_DATA_FILE, DATA_FIELDS)
    initialize_csv(EVENT_LOG_FILE, EVENT_FIELDS)


def save_live_data(data):
    row = {field: data.get(field) for field in DATA_FIELDS}
    with open(LIVE_DATA_FILE, "a", newline="", encoding="utf-8") as file:
        csv.DictWriter(file, fieldnames=DATA_FIELDS).writerow(row)


def update_current_state(data):
    """Publish the latest state safely despite brief Windows/OneDrive locks.

    A unique temporary file prevents collisions with another stale .tmp file.
    os.replace is retried because Windows scanners/sync clients can briefly
    hold the destination file open. If the lock persists, keep the sensor loop
    alive and retry on the next ESP32 record instead of terminating the system.
    """
    target_file = os.path.abspath(CURRENT_STATE_FILE)
    target_dir = os.path.dirname(target_file) or os.getcwd()
    temp_path = None

    try:
        fd, temp_path = tempfile.mkstemp(
            prefix="current_state_", suffix=".tmp", dir=target_dir
        )
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            json.dump(data, file, indent=4)
            file.flush()
            os.fsync(file.fileno())

        last_error = None
        # Up to 10 seconds for transient Windows sharing/OneDrive locks.
        for attempt in range(50):
            try:
                os.replace(temp_path, target_file)
                temp_path = None  # replace moved the temporary file
                return True
            except PermissionError as error:
                last_error = error
                time.sleep(0.2)

        print(
            "\nWARNING: Windows kept current_state.json locked for 10 seconds. "
            "This sensor record was not published; Digital Shadow will continue "
            "and retry with the next record."
        )
        print("File lock details:", last_error)
        return False

    finally:
        if temp_path and os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except OSError:
                pass


# =========================================================
# 5. EVENT LOGGING
# =========================================================

last_event_times = {}


def log_event(event_type, description, value=""):
    now = time.time()
    previous = last_event_times.get(event_type, 0)

    if now - previous < EVENT_COOLDOWN_SECONDS:
        return

    last_event_times[event_type] = now

    event = {
        "timestamp": datetime.now().isoformat(timespec="seconds"),
        "device_id": DEVICE_ID,
        "event_type": event_type,
        "description": description,
        "value": value
    }

    with open(EVENT_LOG_FILE, "a", newline="", encoding="utf-8") as file:
        csv.DictWriter(file, fieldnames=EVENT_FIELDS).writerow(event)

    print("\n[EVENT]", event_type, "-", description)


# =========================================================
# 6. MPU MOTION ANALYSIS
# =========================================================

def calculate_motion(data, calibration):
    if not valid_mpu_readings(data):
        return None

    gx = data["gyro_x_dps"] - calibration["gyro_bias_x"]
    gy = data["gyro_y_dps"] - calibration["gyro_bias_y"]
    gz = data["gyro_z_dps"] - calibration["gyro_bias_z"]

    magnitude = math.sqrt(gx ** 2 + gy ** 2 + gz ** 2)

    return {
        "corrected_gyro_x_dps": round(gx, 3),
        "corrected_gyro_y_dps": round(gy, 3),
        "corrected_gyro_z_dps": round(gz, 3),
        "motion_magnitude_dps": round(magnitude, 3),
        "motion_detected": magnitude > MOTION_THRESHOLD_DPS
    }


# =========================================================
# 7. DIGITAL TWIN ENGINE
# =========================================================

def evaluate_digital_twin(data, motion, calibration):
    dht_healthy = valid_dht_readings(data)
    mpu_healthy = valid_mpu_readings(data)
    hall_healthy = (
        valid_hall_analog(data.get("hall_ao"))
        and valid_hall_digital(data.get("hall_do"))
    )
    ir_healthy = valid_ir_reading(data)
    # User-tested IR logic: LOW (0) = object detected; HIGH (1) = no object.
    # Lid mapping assumes the IR beam sees a target when the lid is closed.
    ir_value = data.get("ir_value")
    lid_state = (
        "CLOSED" if ir_value == 0 else "OPEN"
    ) if ir_healthy else "UNKNOWN"

    sensor_health = (
        "HEALTHY"
        if dht_healthy and mpu_healthy and hall_healthy and ir_healthy
        else "SENSOR_FAULT"
    )

    if motion is None:
        movement_state = "UNKNOWN"
    elif motion["motion_detected"]:
        movement_state = "MOVING"
    else:
        movement_state = "STATIONARY"

    hall_value = data.get("hall_ao")
    if valid_hall_analog(hall_value):
        hall_deviation = hall_value - calibration["hall_reference"]
        magnetic_state = (
            "MAGNETIC_CHANGE"
            if abs(hall_deviation) >= HALL_CHANGE_THRESHOLD
            else "STABLE"
        )
    else:
        hall_deviation = None
        magnetic_state = "UNKNOWN"

    if sensor_health == "SENSOR_FAULT":
        twin_state = "SENSOR_FAULT"
        expected = "All sensors should provide valid readings"
    elif movement_state == "UNKNOWN":
        twin_state = "INSUFFICIENT_DATA"
        expected = "Valid MPU data is expected"
    elif movement_state == "MOVING" and magnetic_state == "MAGNETIC_CHANGE":
        twin_state = "MOVEMENT_AND_MAGNETIC_CHANGE"
        expected = "Movement and magnetic changes are observed"
    elif movement_state == "MOVING":
        twin_state = "MOVEMENT_DETECTED"
        expected = "Toolbox movement is detected"
    elif magnetic_state == "MAGNETIC_CHANGE":
        twin_state = "MAGNETIC_CHANGE_DETECTED"
        expected = "Hall reading differs from its experimental reference"
    elif magnetic_state == "UNKNOWN":
        twin_state = "INSUFFICIENT_DATA"
        expected = "Valid Hall readings are expected"
    else:
        twin_state = "STABLE"
        expected = "Toolbox remains stationary with stable magnetic readings"

    return {
        "twin_state": twin_state,
        "sensor_health": sensor_health,
        "movement_state": movement_state,
        "magnetic_state": magnetic_state,
        "ir_status": data.get("ir_status"),
        "ir_value": ir_value,
        "ir_object_state": ("OBJECT_DETECTED" if ir_value == 0 else "NO_OBJECT_DETECTED") if ir_healthy else "UNKNOWN",
        "lid_state": lid_state,
        "expected_behaviour": expected,
        "observed_behaviour": twin_state,
        "hall_reference": calibration["hall_reference"],
        "hall_deviation": (
            round(hall_deviation, 3) if hall_deviation is not None else None
        ),
        "temperature_c": data.get("temperature_c"),
        "humidity_pct": data.get("humidity_pct"),
        "toolbox_open_closed": lid_state
    }


# =========================================================
# 8. EVENT TRANSITION DETECTION
# =========================================================

previous_hall_do = None
previous_magnetic_state = None
previous_motion_state = False
previous_twin_state = None
previous_sensor_health = {}


def analyze_events(data, motion, twin):
    global previous_hall_do, previous_magnetic_state
    global previous_motion_state, previous_twin_state
    global previous_sensor_health

    sensor_checks = {
        "dht": valid_dht_readings(data),
        "mpu": valid_mpu_readings(data),
        "hall": (
            valid_hall_analog(data.get("hall_ao"))
            and valid_hall_digital(data.get("hall_do"))
        ),
        "ir": valid_ir_reading(data)
    }

    for sensor, is_healthy in sensor_checks.items():
        status = "ok" if is_healthy else "invalid"
        if status != previous_sensor_health.get(sensor):
            if status != "ok":
                log_event(
                    f"{sensor.upper()}_SENSOR_ERROR",
                    f"{sensor.upper()} sensor reading invalid",
                    status
                )
            previous_sensor_health[sensor] = status

    hall_do = data.get("hall_do")
    if valid_hall_digital(hall_do):
        if previous_hall_do is not None and hall_do != previous_hall_do:
            log_event(
                "HALL_STATE_CHANGE",
                "Hall digital output changed",
                hall_do
            )
        previous_hall_do = hall_do

    magnetic_state = twin["magnetic_state"]
    if magnetic_state != previous_magnetic_state:
        if magnetic_state == "MAGNETIC_CHANGE":
            log_event(
                "MAGNETIC_FIELD_CHANGE",
                "Hall reading moved beyond the reference threshold",
                twin["hall_deviation"]
            )
        elif magnetic_state == "STABLE":
            log_event(
                "MAGNETIC_FIELD_STABLE",
                "Hall reading returned within the reference range",
                twin["hall_deviation"]
            )
        previous_magnetic_state = magnetic_state

    ir_value = data.get("ir_value")
    if valid_ir_reading(data):
        ir_state = "OBJECT_DETECTED" if ir_value == 0 else "NO_OBJECT_DETECTED"
        if previous_sensor_health.get("ir") == "ok" and previous_sensor_health.get("ir_value") != ir_value:
            log_event("IR_STATE_CHANGE", "IR object-detection output changed", ir_state)
        previous_sensor_health["ir_value"] = ir_value

    if motion is not None:
        moving = motion["motion_detected"]
        if moving and not previous_motion_state:
            log_event(
                "MOTION_DETECTED",
                "MPU detected movement",
                motion["motion_magnitude_dps"]
            )
        elif not moving and previous_motion_state:
            log_event(
                "MOTION_STOPPED",
                "MPU movement stopped",
                motion["motion_magnitude_dps"]
            )
        previous_motion_state = moving

    current_twin_state = twin["twin_state"]
    if current_twin_state != previous_twin_state:
        log_event(
            "TWIN_STATE_CHANGE",
            "Digital Twin state changed",
            current_twin_state
        )
        previous_twin_state = current_twin_state


# =========================================================
# 9. TERMINAL DISPLAY
# =========================================================

def display_output(data, motion, twin):
    print("\n========================================")
    print("       TOOLBOX DIGITAL SHADOW")
    print("========================================")
    print("DEVICE:", data.get("device_id"))
    print("SEQUENCE:", data.get("seq"))

    print("\n--- ENVIRONMENT ---")
    print("TEMPERATURE:", data.get("temperature_c"), "C")
    print("HUMIDITY:", data.get("humidity_pct"), "%")

    print("\n--- HALL SENSOR ---")
    print("HALL AO:", data.get("hall_ao"))
    print("HALL DO:", data.get("hall_do"))

    print("\n--- MPU SENSOR ---")
    print("MPU STATUS:", data.get("mpu_status"))
    if motion is None:
        print("MOTION DATA UNAVAILABLE")
    else:
        print("MOTION MAGNITUDE:", motion["motion_magnitude_dps"], "deg/s")
        print("MOTION DETECTED:", motion["motion_detected"])

    print("\n--- SENSOR HEALTH ---")
    print("SENSOR HEALTH:", twin["sensor_health"])

    print("\n--- DIGITAL TWIN ---")
    print("TWIN STATE:", twin["twin_state"])
    print("MOVEMENT:", twin["movement_state"])
    print("MAGNETIC CONDITION:", twin["magnetic_state"])
    print("EXPECTED:", twin["expected_behaviour"])
    print("OBSERVED:", twin["observed_behaviour"])
    print("HALL REFERENCE:", twin["hall_reference"])
    print("HALL DEVIATION:", twin["hall_deviation"])
    print("TOOLBOX OPEN/CLOSED:", twin["toolbox_open_closed"])
    print("\nDigital Shadow updated.")
    print("========================================")


# =========================================================
# 10. MAIN PROGRAM
# =========================================================

def main():
    previous_sequence = None
    ser = None

    print("\n========================================")
    print("      TOOLBOX DIGITAL TWIN SYSTEM")
    print("========================================")

    calibration = load_calibration()
    initialize_output_files()

    print("\nConnecting to ESP32 on", PORT)

    try:
        ser = serial.Serial(PORT, BAUD_RATE, timeout=2)
        time.sleep(2)
        print("\nESP32 connected successfully.")

        log_event(
            "SYSTEM_STARTED",
            "Digital Shadow and Digital Twin started",
            PORT
        )

        while True:
            line = ser.readline().decode(
                "utf-8", errors="replace"
            ).strip()

            if not line:
                continue

            if not (line.startswith("{") and line.endswith("}")):
                continue

            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                print("Invalid JSON skipped.")
                continue

            if not isinstance(data, dict):
                print("JSON record is not an object; skipped.")
                continue

            if data.get("device_id") != DEVICE_ID:
                continue

            sequence = data.get("seq")
            if (
                not isinstance(sequence, int)
                or isinstance(sequence, bool)
                or sequence < 0
            ):
                print("Invalid sequence number; record skipped.")
                continue

            if previous_sequence is not None:
                if sequence <= previous_sequence:
                    print("Duplicate or out-of-order sequence skipped.")
                    continue
                if sequence > previous_sequence + 1:
                    log_event(
                        "DATA_SEQUENCE_GAP",
                        "Sensor records were missed",
                        sequence - previous_sequence - 1
                    )

            previous_sequence = sequence
            data["pc_timestamp"] = datetime.now().isoformat(
                timespec="seconds"
            )

            motion = calculate_motion(data, calibration)
            data["motion_analysis"] = motion

            twin = evaluate_digital_twin(data, motion, calibration)
            data["digital_twin"] = twin

            analyze_events(data, motion, twin)

            data["motion_magnitude_dps"] = (
                motion["motion_magnitude_dps"] if motion else None
            )
            data["motion_detected"] = (
                motion["motion_detected"] if motion else None
            )
            data["twin_state"] = twin["twin_state"]
            data["sensor_health"] = twin["sensor_health"]
            data["movement_state"] = twin["movement_state"]
            data["magnetic_state"] = twin["magnetic_state"]
            data["lid_state"] = twin["lid_state"]
            data["ir_object_state"] = twin["ir_object_state"]

            save_live_data(data)
            update_current_state(data)
            display_output(data, motion, twin)

    except serial.SerialException as error:
        print("\nSERIAL CONNECTION ERROR:", error)
        print("Check COM6 and close Arduino Serial Monitor.")

    except KeyboardInterrupt:
        print("\nStopping system...")

    finally:
        if ser is not None and ser.is_open:
            ser.close()
        print("\nSerial connection closed.")
        print("Digital Shadow and Digital Twin stopped.")


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, KeyError) as error:
        print("\nCONFIGURATION ERROR:", error)
    except KeyboardInterrupt:
        print("\nProgram stopped.")
