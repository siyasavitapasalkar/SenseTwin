import csv
import json
import os
import statistics
from datetime import datetime


# =========================================================
# 1. CONFIGURATION
# =========================================================

FILES = {
    "mpu_stationary": "mpu_stationary_baseline.csv",
    "mpu_orientation": "mpu_orientation_calibration.csv",
    "mpu_rotation": "mpu_rotation_calibration.csv",
    "hall_calibration": "hall_calibration_test.csv",
    "hall_distance": "hall_distance_calibration_test_01.csv",
    "hall_flipped": "hall_original_orientation_flipped.csv",
    "hall_repeat": "hall_original_orientation_repeat_01.csv",
}

OUTPUT_FILE = "sensor_identity_profile.json"
IR_LIVE_DATA_FILE = "toolbox_sensor_data_IR.csv"


# =========================================================
# 2. DATA LOADING AND VALIDATION HELPERS
# =========================================================

def load_csv(filename):
    """Load one experiment CSV and return its rows as dictionaries."""
    if not os.path.exists(filename):
        raise FileNotFoundError(
            f"Required experiment file not found: {filename}"
        )

    with open(filename, "r", newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)

        if not reader.fieldnames:
            raise ValueError(f"CSV file has no header: {filename}")

        return list(reader)


def to_number(value):
    """Convert a value to a finite float; return None if invalid."""
    try:
        number = float(value)
        if number != number or abs(number) == float("inf"):
            return None
        return number
    except (ValueError, TypeError):
        return None


def numeric_values(records, field):
    """Return finite numeric values from a field."""
    values = []
    for row in records:
        value = to_number(row.get(field))
        if value is not None:
            values.append(value)
    return values


def status_is_ok(row, field):
    return str(row.get(field, "")).strip().lower() == "ok"


def is_valid_mpu_record(row):
    """MPU record must report OK and contain all six motion readings."""
    required_fields = (
        "accel_x_g", "accel_y_g", "accel_z_g",
        "gyro_x_dps", "gyro_y_dps", "gyro_z_dps",
    )
    return (
        status_is_ok(row, "mpu_status")
        and all(to_number(row.get(field)) is not None
                for field in required_fields)
    )


def is_valid_hall_record(row):
    """
    Hall record is valid when AO is a plausible ESP32 ADC reading
    and DO is a binary digital output. MPU status is NOT used here.
    """
    analog = to_number(row.get("hall_ao"))
    digital = to_number(row.get("hall_do"))

    return (
        analog is not None
        and analog.is_integer()
        and 0 <= analog <= 4095
        and digital is not None
        and digital in (0, 1)
    )


def is_valid_dht_record(row):
    """DHT record must report OK and contain plausible DHT22 values."""
    temperature = to_number(row.get("temperature_c"))
    humidity = to_number(row.get("humidity_pct"))

    return (
        status_is_ok(row, "dht_status")
        and temperature is not None
        and -40 <= temperature <= 80
        and humidity is not None
        and 0 <= humidity <= 100
    )


def is_valid_ir_record(row):
    """IR record must report OK and contain a binary digital output."""
    value = to_number(row.get("ir_value"))
    return (
        status_is_ok(row, "ir_status")
        and value is not None
        and value.is_integer()
        and value in (0, 1)
    )


# =========================================================
# 3. STATISTICAL PROFILE
# =========================================================

def calculate_statistics(values):
    if not values:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "std_dev": None,
            "minimum": None,
            "maximum": None,
        }

    return {
        "count": len(values),
        "mean": round(statistics.mean(values), 4),
        "median": round(statistics.median(values), 4),
        "std_dev": round(
            statistics.stdev(values), 4
        ) if len(values) > 1 else 0,
        "minimum": round(min(values), 4),
        "maximum": round(max(values), 4),
    }


# =========================================================
# 4. SENSOR HEALTH PROFILE
# =========================================================

def calculate_health(records, validator):
    """Calculate health from the sensor-specific record validator."""
    total = len(records)
    valid = sum(1 for row in records if validator(row))

    return {
        "total_readings": total,
        "valid_readings": valid,
        "invalid_readings": total - valid,
        "validity_percentage": round(
            (valid / total) * 100, 2
        ) if total else 0,
    }


# =========================================================
# 5. LOAD EXPERIMENTAL DATA
# =========================================================

print("\n==========================================")
print("     SENSOR IDENTITY PROFILE ENGINE")
print("==========================================\n")

datasets = {}
total_records = 0

for name, filename in FILES.items():
    records = load_csv(filename)
    datasets[name] = records
    total_records += len(records)
    print(f"{filename}: {len(records)} records loaded")

print("\nTotal experimental records:", total_records)


# =========================================================
# 6. MPU-COMPATIBLE SENSOR IDENTITY PROFILE
# =========================================================

stationary = datasets["mpu_stationary"]
orientation = datasets["mpu_orientation"]
rotation = datasets["mpu_rotation"]

accel_fields = ["accel_x_g", "accel_y_g", "accel_z_g"]
gyro_fields = ["gyro_x_dps", "gyro_y_dps", "gyro_z_dps"]

mpu_baseline = {
    field: calculate_statistics(numeric_values(stationary, field))
    for field in accel_fields + gyro_fields
}

mpu_orientation_profile = {
    field: calculate_statistics(numeric_values(orientation, field))
    for field in accel_fields
}

mpu_rotation_profile = {
    field: calculate_statistics(numeric_values(rotation, field))
    for field in gyro_fields
}

mpu_who_am_i = numeric_values(stationary, "mpu_who_am_i")

mpu_identity = {
    "sensor_name": "MPU-compatible inertial sensor",
    "reported_who_am_i": (
        int(statistics.mode(mpu_who_am_i))
        if mpu_who_am_i else None
    ),
    "stationary_baseline": mpu_baseline,
    "orientation_response": mpu_orientation_profile,
    "rotation_response": mpu_rotation_profile,
    "sensor_health": calculate_health(
        stationary + orientation + rotation,
        is_valid_mpu_record
    ),
    "profile_source": [
        FILES["mpu_stationary"],
        FILES["mpu_orientation"],
        FILES["mpu_rotation"],
    ],
}


# =========================================================
# 7. HALL SENSOR IDENTITY PROFILE
# =========================================================

hall_datasets = [
    datasets["hall_calibration"],
    datasets["hall_distance"],
    datasets["hall_flipped"],
    datasets["hall_repeat"],
]

all_hall_records = [
    row for group in hall_datasets for row in group
]

# Keep only valid ADC and digital-output observations for the
# Hall response statistics and digital distribution.
valid_hall_records = [
    row for row in all_hall_records if is_valid_hall_record(row)
]

hall_analog = numeric_values(valid_hall_records, "hall_ao")
hall_digital = numeric_values(valid_hall_records, "hall_do")

# These readings come from the stationary MPU experiment and are
# treated as the observed unmanipulated reference for this setup.
hall_baseline_values = [
    to_number(row.get("hall_ao"))
    for row in stationary
    if to_number(row.get("hall_ao")) is not None
    and to_number(row.get("hall_ao")).is_integer()
    and 0 <= to_number(row.get("hall_ao")) <= 4095
]

hall_identity = {
    "sensor_name": "Hall-effect magnetic sensor",

    "unmanipulated_reference": calculate_statistics(
        hall_baseline_values
    ),

    "overall_analog_response": calculate_statistics(
        hall_analog
    ),

    "digital_output_distribution": {
        "output_0_count": hall_digital.count(0),
        "output_1_count": hall_digital.count(1),
    },

    "calibration_experiments": {
        "magnetic_response": calculate_statistics(
            numeric_values(
                [row for row in datasets["hall_calibration"]
                 if is_valid_hall_record(row)],
                "hall_ao"
            )
        ),
        "distance_response": calculate_statistics(
            numeric_values(
                [row for row in datasets["hall_distance"]
                 if is_valid_hall_record(row)],
                "hall_ao"
            )
        ),
        "flipped_orientation_response": calculate_statistics(
            numeric_values(
                [row for row in datasets["hall_flipped"]
                 if is_valid_hall_record(row)],
                "hall_ao"
            )
        ),
        "repeatability_response": calculate_statistics(
            numeric_values(
                [row for row in datasets["hall_repeat"]
                 if is_valid_hall_record(row)],
                "hall_ao"
            )
        ),
    },

    # Corrected: Hall health is based on Hall AO/DO validity,
    # not on the unrelated mpu_status field.
    "sensor_health": calculate_health(
        all_hall_records,
        is_valid_hall_record
    ),

    "profile_source": [
        FILES["hall_calibration"],
        FILES["hall_distance"],
        FILES["hall_flipped"],
        FILES["hall_repeat"],
    ],
}


# =========================================================
# 8. DHT22 IDENTITY PROFILE
# =========================================================

all_records = [
    row for records in datasets.values() for row in records
]

valid_dht_records = [
    row for row in all_records if is_valid_dht_record(row)
]

temperature_values = numeric_values(
    valid_dht_records, "temperature_c"
)

humidity_values = numeric_values(
    valid_dht_records, "humidity_pct"
)

dht_identity = {
    "sensor_name": "DHT22 temperature and humidity sensor",

    "temperature_profile": calculate_statistics(
        temperature_values
    ),

    "humidity_profile": calculate_statistics(
        humidity_values
    ),

    "sensor_health": calculate_health(
        all_records,
        is_valid_dht_record
    ),

    "profile_note": (
        "Observational profile from mixed experiments; "
        "not a dedicated environmental calibration."
    ),
}


# =========================================================
# 8A. IR LIVE-RECEIVER REFERENCE PROFILE
# =========================================================

ir_records = load_csv(IR_LIVE_DATA_FILE)
valid_ir_records = [
    row for row in ir_records if is_valid_ir_record(row)
]
ir_values = numeric_values(valid_ir_records, "ir_value")

ir_identity = {
    "sensor_name": "Digital infrared obstacle / proximity sensor",
    "gpio_pin": 26,
    "output_type": "digital",
    "active_level": 0,
    "inactive_level": 1,
    "logic_test": {
        "active_level_meaning": "OBJECT_DETECTED",
        "inactive_level_meaning": "NO_OBJECT_DETECTED",
        "test_source": "User-confirmed standalone GPIO26 test",
        "status": "LOGIC_VERIFIED"
    },
    "lid_mapping": {
        "object_detected": "CLOSED",
        "no_object_detected": "OPEN",
        "assumption": "IR beam sees a target when the toolbox lid is physically closed"
    },
    "observed_output_distribution": {
        "output_0_count": sum(1 for value in ir_values if value == 0),
        "output_1_count": sum(1 for value in ir_values if value == 1)
    },
    "observed_output_levels": sorted(set(int(value) for value in ir_values)),
    "observed_output_statistics": calculate_statistics(ir_values),
    "sensor_health": calculate_health(ir_records, is_valid_ir_record),
    "profile_source": IR_LIVE_DATA_FILE,
    "profile_status": "OBSERVED_LIVE_REFERENCE_NOT_PHYSICAL_CALIBRATION",
    "profile_note": (
        "Reference distribution calculated from the supplied 10-minute ESP32 "
        "receiver recording. This records observed binary output behaviour; "
        "it does not establish physical lid alignment or permanent calibration."
    )
}


# =========================================================
# 9. COMBINED SENSOR IDENTITY PROFILE
# =========================================================

identity_profile = {
    "profile_id": "toolbox_01_sensor_identity",
    "device_id": "toolbox_01",
    "generated_at": datetime.now().isoformat(timespec="seconds"),
    "experimental_record_count": total_records,
    "profile_type": "Experimental behavioural identity",

    "sensors": {
        "MPU": mpu_identity,
        "HALL": hall_identity,
        "DHT22": dht_identity,
        "IR": ir_identity
    },

    "limitations": [
        "Profiles describe observed experimental behaviour.",
        "They do not provide cryptographic sensor authentication.",
        "Hall reference depends on magnet placement and orientation.",
        "DHT22 data was collected during mixed experiments.",
        "IR output distribution is based on a 10-minute live receiver recording; physical lid alignment and repeatability still require validation.",
        "Further validation is required for permanent thresholds.",
        "Sensor health percentages use sensor-specific reading validation "
        "and do not prove sensor authenticity.",
    ],
}


# =========================================================
# 10. SAVE PROFILE
# =========================================================

with open(OUTPUT_FILE, "w", encoding="utf-8") as file:
    json.dump(identity_profile, file, indent=4)


# =========================================================
# 11. DISPLAY RESULTS
# =========================================================

print("\n==========================================")
print("       SENSOR IDENTITY PROFILE")
print("==========================================")

print("\nMPU SENSOR")
print("WHO_AM_I:", mpu_identity["reported_who_am_i"])
print(
    "MPU valid readings:",
    mpu_identity["sensor_health"]["valid_readings"],
    "/",
    mpu_identity["sensor_health"]["total_readings"],
    f'({mpu_identity["sensor_health"]["validity_percentage"]}%)'
)

print("\nHALL SENSOR")
print(
    "Unmanipulated analog reference:",
    hall_identity["unmanipulated_reference"]["mean"]
)
print(
    "Overall analog range:",
    hall_identity["overall_analog_response"]["minimum"],
    "to",
    hall_identity["overall_analog_response"]["maximum"]
)
print(
    "Hall valid readings:",
    hall_identity["sensor_health"]["valid_readings"],
    "/",
    hall_identity["sensor_health"]["total_readings"],
    f'({hall_identity["sensor_health"]["validity_percentage"]}%)'
)

print("\nDHT22 SENSOR")
print(
    "Temperature range:",
    dht_identity["temperature_profile"]["minimum"],
    "to",
    dht_identity["temperature_profile"]["maximum"],
    "C"
)
print(
    "Humidity range:",
    dht_identity["humidity_profile"]["minimum"],
    "to",
    dht_identity["humidity_profile"]["maximum"],
    "%"
)
print(
    "DHT valid readings:",
    dht_identity["sensor_health"]["valid_readings"],
    "/",
    dht_identity["sensor_health"]["total_readings"],
    f'({dht_identity["sensor_health"]["validity_percentage"]}%)'
)

print("\nIR SENSOR")
print(
    "IR valid readings:",
    ir_identity["sensor_health"]["valid_readings"],
    "/",
    ir_identity["sensor_health"]["total_readings"],
    f'({ir_identity["sensor_health"]["validity_percentage"]}%)'
)
print("IR output distribution:", ir_identity["observed_output_distribution"])
print("IR observed levels:", ir_identity["observed_output_levels"])

print("\nTOTAL RECORDS:", total_records)
print("\nIdentity profile generated successfully.")
print("Output file:", OUTPUT_FILE)
print("==========================================")
