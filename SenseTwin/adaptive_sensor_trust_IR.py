import json
import os
import time
import math
from datetime import datetime, timezone


# =========================================================
# 1. CONFIGURATION
# =========================================================

PROFILE_FILE = "sensor_identity_profile.json"
CURRENT_STATE_FILE = "current_state.json"
OUTPUT_FILE = "trust_scores.json"

POLL_INTERVAL = 0.5
DEVICE_ID = "toolbox_01"

# A current-state file older than this is not evaluated.
# This is a file-update freshness check, not a sensor timestamp check.
MAX_STATE_FILE_AGE_SECONDS = 10

# Hall response envelope: allow a modest margin around the
# observed experimental range. This remains a broad validity check,
# not a strong sensor-authentication test.
HALL_ENVELOPE_MARGIN = 100

MPU_FIELDS = [
    "accel_x_g", "accel_y_g", "accel_z_g",
    "gyro_x_dps", "gyro_y_dps", "gyro_z_dps",
]


# =========================================================
# 2. LOAD AND VALIDATE SENSOR IDENTITY PROFILE
# =========================================================

def load_profile():
    if not os.path.exists(PROFILE_FILE):
        raise FileNotFoundError(
            f"{PROFILE_FILE} not found. Generate the sensor identity profile first."
        )

    with open(PROFILE_FILE, "r", encoding="utf-8") as file:
        profile = json.load(file)

    if not isinstance(profile, dict) or not isinstance(profile.get("sensors"), dict):
        raise ValueError("Invalid sensor identity profile: 'sensors' section missing.")

    for sensor in ("MPU", "HALL", "DHT22"):
        if not isinstance(profile["sensors"].get(sensor), dict):
            raise ValueError(f"Invalid sensor identity profile: {sensor} section missing.")

    return profile


# =========================================================
# 3. GENERAL VALIDATION FUNCTIONS
# =========================================================

def valid_number(value):
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def bounded(value, minimum, maximum):
    return valid_number(value) and minimum <= value <= maximum


def status_is_ok(value):
    return isinstance(value, str) and value.strip().lower() == "ok"


def trust_category(score):
    if score >= 85:
        return "HIGH"
    if score >= 60:
        return "MODERATE"
    return "LOW"


def valid_profile_range(stats):
    """Return (minimum, maximum) only when profile statistics are usable."""
    if not isinstance(stats, dict):
        return None

    minimum = stats.get("minimum")
    maximum = stats.get("maximum")

    if not valid_number(minimum) or not valid_number(maximum):
        return None

    if minimum > maximum:
        return None

    return minimum, maximum


# =========================================================
# 4. MPU TRUST EVALUATION
# =========================================================

def evaluate_mpu(data, profile):
    score = 0
    factors = {}

    mpu_profile = profile["sensors"]["MPU"]

    # A. Communication status: 40 points
    status_valid = status_is_ok(data.get("mpu_status"))
    factors["communication"] = 40 if status_valid else 0
    score += factors["communication"]

    # B. Reading completeness: 25 points
    valid_count = sum(
        valid_number(data.get(field)) for field in MPU_FIELDS
    )

    factors["reading_completeness"] = round(
        25 * valid_count / len(MPU_FIELDS), 2
    )
    score += factors["reading_completeness"]

    # C. Experimental response envelope: 20 points
    # Acceleration limits are taken from orientation experiments.
    # Gyroscope limits are taken from rotation experiments.
    orientation = mpu_profile.get("orientation_response", {})
    rotation = mpu_profile.get("rotation_response", {})

    envelope_checks = []

    for field in ("accel_x_g", "accel_y_g", "accel_z_g"):
        value = data.get(field)
        limits = valid_profile_range(orientation.get(field))

        if valid_number(value) and limits is not None:
            low, high = limits
            envelope_checks.append(low - 0.15 <= value <= high + 0.15)
        else:
            envelope_checks.append(False)

    for field in ("gyro_x_dps", "gyro_y_dps", "gyro_z_dps"):
        value = data.get(field)
        limits = valid_profile_range(rotation.get(field))

        if valid_number(value) and limits is not None:
            low, high = limits
            envelope_checks.append(low - 10 <= value <= high + 10)
        else:
            envelope_checks.append(False)

    envelope_ratio = sum(envelope_checks) / len(envelope_checks)
    factors["experimental_response"] = round(20 * envelope_ratio, 2)
    score += factors["experimental_response"]

    # D. Stationary consistency: 15 points
    # Only evaluated when the Digital Twin explicitly reports STATIONARY.
    movement_state = data.get("digital_twin", {}).get("movement_state")
    stationary_score = None

    if movement_state == "STATIONARY":
        motion = data.get("motion_analysis")
        magnitude = (
            motion.get("motion_magnitude_dps")
            if isinstance(motion, dict)
            else None
        )

        if status_valid and valid_count == len(MPU_FIELDS) and valid_number(magnitude):
            if magnitude <= 1.5:
                stationary_score = 15
            elif magnitude <= 4:
                stationary_score = 10
            elif magnitude <= 8:
                stationary_score = 5
            else:
                stationary_score = 0
        else:
            stationary_score = 0

        factors["stationary_consistency"] = stationary_score
        score += stationary_score

    else:
        factors["stationary_consistency"] = None

        # Do not penalize genuine movement. Normalize the three
        # applicable factors to a 100-point scale.
        applicable_score = (
            factors["communication"]
            + factors["reading_completeness"]
            + factors["experimental_response"]
        )
        score = applicable_score / 85 * 100

    score = round(max(0, min(100, score)), 2)

    return {
        "trust_score": score,
        "trust_level": trust_category(score),
        "evaluation_factors": factors,
    }


# =========================================================
# 5. HALL SENSOR TRUST EVALUATION
# =========================================================

def evaluate_hall(data, profile):
    score = 0
    factors = {}

    hall_profile = profile["sensors"]["HALL"]

    hall_analog = data.get("hall_ao")
    hall_digital = data.get("hall_do")

    # A. Valid analog reading: 40 points
    analog_valid = (
        isinstance(hall_analog, int)
        and not isinstance(hall_analog, bool)
        and 0 <= hall_analog <= 4095
    )

    factors["analog_reading_validity"] = 40 if analog_valid else 0
    score += factors["analog_reading_validity"]

    # B. Valid digital reading: 30 points
    digital_valid = (
        isinstance(hall_digital, int)
        and not isinstance(hall_digital, bool)
        and hall_digital in (0, 1)
    )

    factors["digital_reading_validity"] = 30 if digital_valid else 0
    score += factors["digital_reading_validity"]

    # C. Experimental response envelope: 30 points
    observed = hall_profile.get("overall_analog_response", {})
    limits = valid_profile_range(observed)

    if analog_valid and limits is not None:
        low, high = limits
        lower_limit = max(0, low - HALL_ENVELOPE_MARGIN)
        upper_limit = min(4095, high + HALL_ENVELOPE_MARGIN)

        response_valid = lower_limit <= hall_analog <= upper_limit
        response_score = 30 if response_valid else 0
        factors["experimental_response_envelope"] = {
            "score": response_score,
            "observed_minimum": low,
            "observed_maximum": high,
            "allowed_minimum": lower_limit,
            "allowed_maximum": upper_limit,
            "within_envelope": response_valid,
        }
    else:
        response_score = 0
        factors["experimental_response_envelope"] = {
            "score": 0,
            "within_envelope": False,
            "reason": "Invalid reading or unusable Hall profile range",
        }

    score += response_score
    score = round(max(0, min(100, score)), 2)

    return {
        "trust_score": score,
        "trust_level": trust_category(score),
        "evaluation_factors": factors,
        "magnetic_change_is_not_a_fault": True,
        "assessment_note": (
            "The Hall envelope checks whether readings fall within the "
            "observed experimental range plus a margin. It does not prove "
            "sensor identity or detect every form of spoofing."
        ),
    }


# =========================================================
# 6. DHT22 TRUST EVALUATION
# =========================================================

def evaluate_dht(data, profile):
    score = 0
    factors = {}

    temperature = data.get("temperature_c")
    humidity = data.get("humidity_pct")

    # A. Communication status: 40 points
    status_valid = status_is_ok(data.get("dht_status"))
    factors["communication"] = 40 if status_valid else 0
    score += factors["communication"]

    # B. Reading completeness: 30 points
    temp_valid = valid_number(temperature)
    humidity_valid = valid_number(humidity)

    valid_count = int(temp_valid) + int(humidity_valid)
    factors["reading_completeness"] = round(30 * valid_count / 2, 2)
    score += factors["reading_completeness"]

    # C. Physical validity: 30 points
    temp_physical = bounded(temperature, -40, 80)
    humidity_physical = bounded(humidity, 0, 100)

    physical_count = int(temp_physical) + int(humidity_physical)
    factors["physical_validity"] = round(30 * physical_count / 2, 2)
    score += factors["physical_validity"]

    score = round(max(0, min(100, score)), 2)

    return {
        "trust_score": score,
        "trust_level": trust_category(score),
        "evaluation_factors": factors,
        "profile_note": (
            "Environmental readings are not penalized merely for changing. "
            "This version does not yet evaluate temporal continuity."
        ),
    }



# =========================================================
# 6A. IR SENSOR TRUST EVALUATION
# =========================================================

def evaluate_ir(data, profile):
    ir_profile = profile.get("sensors", {}).get("IR", {})
    status_valid = status_is_ok(data.get("ir_status"))
    value = data.get("ir_value")
    value_valid = (
        isinstance(value, int)
        and not isinstance(value, bool)
        and value in (0, 1)
    )

    # The recorded receiver dataset supplies an observed-level reference.
    # This checks whether the current binary level appeared in that dataset;
    # it is not a physical alignment or sensor-authentication test.
    observed_levels = ir_profile.get("observed_output_levels", [])
    reference_level_valid = value_valid and value in observed_levels

    score = (
        (40 if status_valid else 0)
        + (40 if value_valid else 0)
        + (20 if reference_level_valid else 0)
    )
    score = round(max(0, min(100, score)), 2)

    return {
        "trust_score": score,
        "trust_level": trust_category(score),
        "evaluation_factors": {
            "communication": 40 if status_valid else 0,
            "binary_reading_validity": 40 if value_valid else 0,
            "observed_reference_level": 20 if reference_level_valid else 0
        },
        "object_state": (
            "OBJECT_DETECTED" if value == 0 else "NO_OBJECT_DETECTED"
        ) if value_valid and status_valid else "UNKNOWN",
        "lid_state": (
            "CLOSED" if value == 0 else "OPEN"
        ) if value_valid and status_valid else "UNKNOWN",
        "calibration_status": ir_profile.get(
            "profile_status",
            ir_profile.get("logic_test", {}).get("status", "NOT_CALIBRATED")
        ),
        "observed_output_distribution": ir_profile.get(
            "observed_output_distribution", {}
        ),
        "assessment_note": (
            "IR trust evaluates communication, binary format, and whether the "
            "current level was observed in the supplied receiver recording. "
            "It does not prove sensor identity, physical alignment, or lid-state accuracy."
        )
    }

# =========================================================
# 7. ADAPTIVE TRUST ENGINE
# =========================================================

def calculate_all_trust(data, profile):
    if not isinstance(data, dict):
        raise ValueError("Current state must contain a JSON object.")

    mpu = evaluate_mpu(data, profile)
    hall = evaluate_hall(data, profile)
    dht = evaluate_dht(data, profile)
    ir = evaluate_ir(data, profile)

    return {
        "device_id": DEVICE_ID,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "sensors": {
            "MPU": mpu,
            "HALL": hall,
            "DHT22": dht,
            "IR": ir,
        },
        "trust_model": {
            "version": "1.2",
            "method": "Rule-based adaptive trust evaluation",
            "score_range": "0-100",
            "interpretation": {
                "HIGH": "85-100",
                "MODERATE": "60-84",
                "LOW": "0-59",
            },
            "limitations": [
                "Scores are rule-based reliability indicators, not probabilities.",
                "Scores do not provide cryptographic sensor authentication.",
                "IR score also checks whether the binary level appeared in the supplied receiver reference; it is not a physical calibration or authenticity proof.",
                "Hall response envelope is based on the recorded experimental range.",
                "DHT temporal continuity is not evaluated in this version.",
            ],
        },
    }


# =========================================================
# 8. SAVE TRUST RESULTS
# =========================================================

def save_trust_results(results):
    temporary_file = OUTPUT_FILE + ".tmp"

    with open(temporary_file, "w", encoding="utf-8") as file:
        json.dump(results, file, indent=4)

    os.replace(temporary_file, OUTPUT_FILE)


# =========================================================
# 9. DISPLAY TRUST RESULTS
# =========================================================

def display_results(results):
    print("\n==========================================")
    print("       ADAPTIVE SENSOR TRUST ENGINE")
    print("==========================================")

    for sensor, result in results["sensors"].items():
        print("\nSENSOR:", sensor)
        print("TRUST SCORE:", result["trust_score"], "/ 100")
        print("TRUST LEVEL:", result["trust_level"])
        print("EVALUATION FACTORS:")

        for factor, value in result["evaluation_factors"].items():
            print(" ", factor, ":", value)

    print("\nTrust scores updated successfully.")
    print("Output:", OUTPUT_FILE)
    print("==========================================")


# =========================================================
# 10. MAIN MONITORING LOOP
# =========================================================

def main():
    print("\n==========================================")
    print("      ADAPTIVE SENSOR TRUST SYSTEM")
    print("==========================================")

    profile = load_profile()

    if not os.path.exists(CURRENT_STATE_FILE):
        raise FileNotFoundError(
            "current_state.json not found. "
            "Start digital_shadow.py first."
        )

    print("Sensor identity profile loaded.")
    print("Waiting for Digital Shadow updates...\n")

    previous_signature = None

    while True:
        try:
            modified = os.path.getmtime(CURRENT_STATE_FILE)
            file_age = time.time() - modified

            if file_age > MAX_STATE_FILE_AGE_SECONDS:
                print(
                    f"Waiting: current_state.json is stale "
                    f"({file_age:.1f} seconds old)."
                )
                time.sleep(POLL_INTERVAL)
                continue

            # Read the file. A partially written JSON file is handled
            # by JSONDecodeError and retried on the next polling cycle.
            with open(CURRENT_STATE_FILE, "r", encoding="utf-8") as file:
                data = json.load(file)

            if not isinstance(data, dict):
                raise ValueError("current_state.json must contain a JSON object.")

            if data.get("device_id") != DEVICE_ID:
                time.sleep(POLL_INTERVAL)
                continue

            sequence = data.get("seq")
            signature = (modified, sequence)

            if signature == previous_signature:
                time.sleep(POLL_INTERVAL)
                continue

            results = calculate_all_trust(data, profile)

            # Preserve this field for synchronization with the
            # Cross-Sensor Correlation module.
            results["source_sequence"] = sequence

            save_trust_results(results)
            display_results(results)

            previous_signature = signature

            time.sleep(POLL_INTERVAL)

        except json.JSONDecodeError:
            print("Current state is temporarily unavailable; retrying.")
            time.sleep(POLL_INTERVAL)

        except OSError as error:
            print("File access error:", error)
            time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:
            print("\nAdaptive Trust Engine stopped.")
            break


if __name__ == "__main__":
    try:
        main()
    except (FileNotFoundError, ValueError, KeyError) as error:
        print("\nCONFIGURATION ERROR:", error)
    except KeyboardInterrupt:
        print("\nProgram stopped.")
