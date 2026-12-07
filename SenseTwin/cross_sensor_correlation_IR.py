import json
import csv
import os
import time
import math

from datetime import datetime

# =========================================================
# 1. CONFIGURATION
# =========================================================

CURRENT_STATE_FILE = "current_state.json"
TRUST_FILE = "trust_scores.json"

OUTPUT_FILE = "correlation_state.json"
EVENT_FILE = "correlation_events.csv"

DEVICE_ID = "toolbox_01"

POLL_INTERVAL = 0.5
TRUST_MINIMUM = 60

EVENT_FIELDS = [
    "timestamp",
    "sequence",
    "event_type",
    "description",
    "mpu_state",
    "hall_state",
    "dht_state",
    "ir_state",
    "lid_state",
    "correlation_confidence"
]

# =========================================================
# 2. FILE INITIALIZATION
# =========================================================

def initialize_event_file():

    if not os.path.exists(EVENT_FILE) or os.path.getsize(EVENT_FILE) == 0:

        with open(EVENT_FILE, "w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=EVENT_FIELDS)
            writer.writeheader()

    else:
        # Preserve existing event rows while adding the two IR columns
        # if this file was created by an earlier version of the module.
        with open(EVENT_FILE, "r", newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            existing_fields = reader.fieldnames or []
            if not all(field in existing_fields for field in ("ir_state", "lid_state")):
                existing_rows = list(reader)
                temporary_file = EVENT_FILE + ".tmp"
                with open(temporary_file, "w", newline="", encoding="utf-8") as updated_file:
                    writer = csv.DictWriter(updated_file, fieldnames=EVENT_FIELDS)
                    writer.writeheader()
                    for row in existing_rows:
                        writer.writerow(row)
                os.replace(temporary_file, EVENT_FILE)


initialize_event_file()

# =========================================================
# 3. FILE READING
# =========================================================

def read_json(filename):

    if not os.path.exists(filename):
        return None

    try:

        with open(filename, "r") as file:
            return json.load(file)

    except (json.JSONDecodeError, OSError):
        return None


def valid_number(value):

    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


# =========================================================
# 4. EVENT LOGGING
# =========================================================

def log_correlation_event(result):

    event = {
        "timestamp": result["generated_at"],
        "sequence": result["source_sequence"],
        "event_type": result["correlation_state"],
        "description": result["interpretation"],
        "mpu_state": result["mpu_observation"],
        "hall_state": result["hall_observation"],
        "dht_state": result["environmental_context"],
        "ir_state": result["ir_observation"],
        "lid_state": result["lid_state"],
        "correlation_confidence": result["correlation_confidence"]
    }

    with open(EVENT_FILE, "a", newline="") as file:

        writer = csv.DictWriter(
            file,
            fieldnames=EVENT_FIELDS
        )

        writer.writerow(event)


# =========================================================
# 5. SAVE CURRENT CORRELATION STATE
# =========================================================

def save_result(result):

    temporary_file = OUTPUT_FILE + ".tmp"

    with open(temporary_file, "w") as file:

        json.dump(
            result,
            file,
            indent=4
        )

    os.replace(temporary_file, OUTPUT_FILE)


# =========================================================
# 6. CROSS-SENSOR CORRELATION
# =========================================================

def correlate_sensors(data, trust):

    # -----------------------------------------------------
    # A. Read sensor observations
    # -----------------------------------------------------

    mpu_status = data.get("mpu_status")
    hall_value = data.get("hall_ao")
    hall_digital = data.get("hall_do")
    dht_status = data.get("dht_status")
    ir_status = data.get("ir_status")
    ir_value = data.get("ir_value")

    twin = data.get("digital_twin", {})

    movement = twin.get("movement_state", "UNKNOWN")
    magnetic = twin.get("magnetic_state", "UNKNOWN")

    # -----------------------------------------------------
    # B. Read individual trust scores
    # -----------------------------------------------------

    sensors = trust.get("sensors", {})

    mpu_trust = sensors.get("MPU", {}).get("trust_score", 0)
    hall_trust = sensors.get("HALL", {}).get("trust_score", 0)
    dht_trust = sensors.get("DHT22", {}).get("trust_score", 0)
    ir_trust = sensors.get("IR", {}).get("trust_score", 0)

    # -----------------------------------------------------
    # C. Validate observations
    # -----------------------------------------------------

    mpu_valid = (
        mpu_status == "ok"
        and movement in ("MOVING", "STATIONARY")
    )

    hall_valid = (
        isinstance(hall_value, int)
        and not isinstance(hall_value, bool)
        and 0 <= hall_value <= 4095
        and isinstance(hall_digital, int)
        and not isinstance(hall_digital, bool)
        and hall_digital in (0, 1)
        and magnetic in ("STABLE", "MAGNETIC_CHANGE")
    )

    ir_valid = (
        ir_status == "ok"
        and isinstance(ir_value, int)
        and not isinstance(ir_value, bool)
        and ir_value in (0, 1)
    )

    dht_valid = (
        dht_status == "ok"
        and valid_number(data.get("temperature_c"))
        and valid_number(data.get("humidity_pct"))
        and 0 <= data.get("humidity_pct") <= 100
    )

    # -----------------------------------------------------
    # D. Determine sensor confidence
    # -----------------------------------------------------

    mpu_usable = (
        mpu_valid and valid_number(mpu_trust)
        and mpu_trust >= TRUST_MINIMUM
    )

    hall_usable = (
        hall_valid and valid_number(hall_trust)
        and hall_trust >= TRUST_MINIMUM
    )

    dht_usable = (
        dht_valid and valid_number(dht_trust)
        and dht_trust >= TRUST_MINIMUM
    )

    ir_usable = (
        ir_valid and valid_number(ir_trust)
        and ir_trust >= TRUST_MINIMUM
    )

    # -----------------------------------------------------
    # E. Correlate MPU and Hall observations
    # -----------------------------------------------------

    if not mpu_usable or not hall_usable:

        correlation_state = "INSUFFICIENT_SENSOR_EVIDENCE"

        interpretation = (
            "MPU and Hall sensor evidence is not sufficiently "
            "valid or trusted for correlation."
        )

        relevant_scores = []

        if mpu_usable:
            relevant_scores.append(mpu_trust)

        if hall_usable:
            relevant_scores.append(hall_trust)

    else:

        relevant_scores = [mpu_trust, hall_trust]

        if movement == "STATIONARY" and magnetic == "STABLE":

            correlation_state = "NO_SIGNIFICANT_CHANGE"

            interpretation = (
                "MPU reports stationary behaviour and Hall "
                "sensor reports a stable magnetic condition."
            )

        elif movement == "STATIONARY" and magnetic == "MAGNETIC_CHANGE":

            correlation_state = "MAGNETIC_CHANGE_WITHOUT_MOVEMENT"

            interpretation = (
                "Hall sensor reports a magnetic change while "
                "the MPU does not detect significant movement."
            )

        elif movement == "MOVING" and magnetic == "STABLE":

            correlation_state = "MOVEMENT_WITHOUT_MAGNETIC_CHANGE"

            interpretation = (
                "MPU detects movement while Hall sensor "
                "reports a stable magnetic condition."
            )

        elif movement == "MOVING" and magnetic == "MAGNETIC_CHANGE":

            correlation_state = "MOVEMENT_AND_MAGNETIC_CHANGE"

            interpretation = (
                "MPU detects movement and Hall sensor "
                "simultaneously reports a magnetic change."
            )

        else:

            correlation_state = "UNCLASSIFIED"

            interpretation = (
                "The current observations do not match "
                "a defined correlation condition."
            )

    # -----------------------------------------------------
    # IR lid interpretation: LOW means object detected (lid CLOSED),
    # HIGH means no object detected (lid OPEN), based on the user's test.
    # Physical mapping assumes the beam sees a target only when closed.
    ir_observation = (
        "OBJECT_DETECTED" if ir_value == 0 else "NO_OBJECT_DETECTED"
    ) if ir_usable else "UNKNOWN"
    lid_state = (
        "CLOSED" if ir_value == 0 else "OPEN"
    ) if ir_usable else "UNKNOWN"

    if ir_usable and mpu_usable:
        if lid_state == "OPEN" and movement == "MOVING":
            interpretation += " IR reports the lid target absent (OPEN) while the MPU detects movement."
        elif lid_state == "OPEN" and movement == "STATIONARY":
            interpretation += " IR reports the lid target absent (OPEN) while the toolbox is stationary."
        elif lid_state == "CLOSED" and movement == "MOVING":
            interpretation += " IR reports the lid target present (CLOSED) while the MPU detects movement."
    elif not ir_usable:
        interpretation += " IR lid evidence is unavailable or below the trust threshold."

    # F. Calculate correlation confidence
    # -----------------------------------------------------

    if relevant_scores:

        confidence = round(
            sum(relevant_scores) / len(relevant_scores),
            2
        )

    else:

        confidence = 0

    # -----------------------------------------------------
    # G. Environmental context
    # -----------------------------------------------------

    if dht_usable:

        environmental_context = {

            "status": "VALID",

            "temperature_c": data.get("temperature_c"),

            "humidity_pct": data.get("humidity_pct"),

            "trust_score": dht_trust
        }

    else:

        environmental_context = {
            "status": "UNAVAILABLE_OR_LOW_TRUST"
        }

    # -----------------------------------------------------
    # H. Generate combined result
    # -----------------------------------------------------

    result = {

        "device_id": DEVICE_ID,

        "generated_at": datetime.now().isoformat(
            timespec="seconds"
        ),

        "source_sequence": data.get("seq"),

        "mpu_observation": movement,

        "hall_observation": magnetic,

        "hall_analog": hall_value,

        "hall_digital": hall_digital,
        "ir_observation": ir_observation,
        "ir_value": ir_value,
        "lid_state": lid_state,

        "correlation_state": correlation_state,

        "interpretation": interpretation,

        "correlation_confidence": confidence,

        "sensor_evidence": {

            "MPU": {
                "valid": mpu_valid,
                "usable": mpu_usable,
                "trust_score": mpu_trust
            },

            "HALL": {
                "valid": hall_valid,
                "usable": hall_usable,
                "trust_score": hall_trust
            },

            "DHT22": {
                "valid": dht_valid,
                "usable": dht_usable,
                "trust_score": dht_trust
            },
            "IR": {
                "valid": ir_valid,
                "usable": ir_usable,
                "trust_score": ir_trust
            }
        },

        "environmental_context": environmental_context,

        "security_conclusion": (
            "NOT_ESTABLISHED_BY_SENSOR_CORRELATION_ALONE"
        )
    }

    return result


# =========================================================
# 7. DISPLAY RESULTS
# =========================================================

def display_result(result):

    print("\n==========================================")

    print("       CROSS-SENSOR CORRELATION")

    print("==========================================")

    print("DEVICE:", result["device_id"])

    print("SEQUENCE:", result["source_sequence"])

    print("\n--- SENSOR OBSERVATIONS ---")

    print("MPU:", result["mpu_observation"])

    print("HALL:", result["hall_observation"])

    print("HALL AO:", result["hall_analog"])

    print("HALL DO:", result["hall_digital"])
    print("IR:", result["ir_observation"])
    print("LID STATE:", result["lid_state"])

    print("\n--- CORRELATION RESULT ---")

    print("STATE:", result["correlation_state"])

    print("INTERPRETATION:", result["interpretation"])

    print(
        "CORRELATION CONFIDENCE:",
        result["correlation_confidence"],
        "%"
    )

    print("\n--- SENSOR TRUST ---")

    for sensor, evidence in result["sensor_evidence"].items():

        print(
            sensor,
            ":",
            evidence["trust_score"],
            "/ 100"
        )

    print("\n--- ENVIRONMENTAL CONTEXT ---")

    print(
        "DHT22:",
        result["environmental_context"]
    )

    print("\nCorrelation state updated.")

    print("==========================================")


# =========================================================
# 8. MAIN MONITORING LOOP
# =========================================================

def main():

    print("\n==========================================")

    print("      CROSS-SENSOR CORRELATION ENGINE")

    print("==========================================")

    if not os.path.exists(CURRENT_STATE_FILE):
        raise FileNotFoundError(CURRENT_STATE_FILE)

    if not os.path.exists(TRUST_FILE):
        raise FileNotFoundError(TRUST_FILE)

    print("Digital Shadow file detected.")

    print("Trust score file detected.")

    print("Waiting for synchronized readings...\n")

    last_sequence = None

    while True:

        try:

            data = read_json(CURRENT_STATE_FILE)

            trust = read_json(TRUST_FILE)

            if data is None or trust is None:

                time.sleep(POLL_INTERVAL)
                continue

            if data.get("device_id") != DEVICE_ID:

                time.sleep(POLL_INTERVAL)
                continue

            sequence = data.get("seq")

            # Avoid evaluating the same record repeatedly.
            if sequence == last_sequence:

                time.sleep(POLL_INTERVAL)
                continue

            # Ensure the trust result belongs to this exact
            # Digital Shadow reading.
            if trust.get("source_sequence") != sequence:

                time.sleep(POLL_INTERVAL)
                continue

            result = correlate_sensors(data, trust)

            save_result(result)

            log_correlation_event(result)

            display_result(result)

            last_sequence = sequence

            time.sleep(POLL_INTERVAL)

        except (json.JSONDecodeError, OSError):

            time.sleep(POLL_INTERVAL)

        except KeyboardInterrupt:

            print("\nCross-Sensor Correlation Engine stopped.")

            break


if __name__ == "__main__":

    try:

        main()

    except FileNotFoundError as error:

        print("\nMISSING FILE:", error)

        print("Start the Digital Shadow and Trust Engine first.")

    except KeyboardInterrupt:

        print("\nProgram stopped.")
