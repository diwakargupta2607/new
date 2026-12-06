"""Database initialization, schema, and realistic Amber Group AC R&D demo seeding."""
import hashlib
import hmac
import json
import math
import os
import random
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
UPLOAD_DIR = os.path.join(DATA_DIR, "uploads")
DEFAULT_DB_PATH = os.path.join(DATA_DIR, "amber_iot.db")

AC_MODELS = [
    ("AC_1.0_TON_INV", "1 Ton", "1.0T Inverter Split (R32)"),
    ("AC_1.5_TON", "1.5 Ton", "1.5T 5-Star Inverter Split"),
    ("AC_1.5_TON_HD", "1.5 Ton", "1.5T Heavy Duty Tropical"),
    ("AC_2.0_TON", "2 Ton", "2.0T Dual-Inverter Split"),
    ("AC_2.0_TON_CAS", "2 Ton", "2.0T Light Commercial Cassette"),
]

TESTING_LOCATIONS = [
    "Rajpura Psychrometric Lab",
    "Rajpura Endurance Chamber",
    "Gurugram Field Site - North",
    "Delhi NCR - Peak Summer",
    "Faridabad R&D Lab",
    "Jaipur Hot-Dry Field Zone",
    "Ahmedabad Thermal Test",
    "Mumbai Coastal Humidity",
    "Chennai High-Humidity Field",
    "Hyderabad Field Cluster",
    "Bengaluru Mixed Climate",
    "Pune Field Trial Hub",
]

ENGINEERS = [
    "Nav Raj Sharma (AGM-R&D)",
    "Diwakar Verma (IoT Lead)",
    "Rajkamal Singh (Field Eng)",
    "Priya Nair (HVAC Validation)",
    "Amitabh Kulkarni (Thermal Eng)",
    "Sandeep Gill (Reliability Lab)",
]

FIRMWARE_VERSIONS = ["v2.4.1", "v2.4.0", "v2.3.8", "v2.2.5"]
HW_VERSIONS = ["ANR-M1-RevC", "ANR-M1-RevB", "ANR-LOG-X1"]


def hash_password(password: str, salt: str | None = None) -> str:
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120000)
    return f"pbkdf2_sha256${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, salt, hex_digest = stored_hash.split("$", 2)
        if algo != "pbkdf2_sha256":
            return False
        candidate = hash_password(password, salt)
        return hmac.compare_digest(candidate, stored_hash)
    except Exception:
        return False


def get_conn(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK(role IN ('Admin', 'R&D Engineer', 'Viewer')),
            department TEXT DEFAULT 'R&D',
            status TEXT DEFAULT 'Active',
            created_at TEXT NOT NULL,
            last_login TEXT
        );

        CREATE TABLE IF NOT EXISTS sessions (
            token TEXT PRIMARY KEY,
            user_id INTEGER NOT NULL,
            expires_at TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS devices (
            device_id TEXT PRIMARY KEY,
            serial_number TEXT UNIQUE NOT NULL,
            model TEXT NOT NULL,
            capacity TEXT NOT NULL,
            firmware_version TEXT NOT NULL,
            hardware_version TEXT NOT NULL,
            iot_module_id TEXT NOT NULL,
            testing_location TEXT NOT NULL,
            wifi_status TEXT NOT NULL,
            cloud_status TEXT NOT NULL,
            rssi INTEGER NOT NULL,
            last_communication TEXT NOT NULL,
            device_status TEXT NOT NULL,
            is_testing INTEGER NOT NULL DEFAULT 0,
            uptime_sec INTEGER NOT NULL DEFAULT 0,
            transmission_interval_sec INTEGER NOT NULL DEFAULT 10,
            mqtt_status TEXT NOT NULL DEFAULT 'Connected',
            wifi_ssid TEXT NOT NULL DEFAULT 'Amber_RND_Lab_WiFi',
            trial_category TEXT NOT NULL DEFAULT 'New Development',
            power_state TEXT NOT NULL DEFAULT 'ON',
            mode TEXT NOT NULL DEFAULT 'COOL',
            set_temperature REAL NOT NULL DEFAULT 24.0,
            room_temperature REAL NOT NULL DEFAULT 25.5,
            fan_speed TEXT NOT NULL DEFAULT 'HIGH',
            compressor_status TEXT NOT NULL DEFAULT 'ON',
            operating_duration_min INTEGER NOT NULL DEFAULT 120,
            voltage REAL NOT NULL DEFAULT 230.0,
            current_amp REAL NOT NULL DEFAULT 5.2,
            power_watt REAL NOT NULL DEFAULT 1100.0,
            energy_kwh REAL NOT NULL DEFAULT 2.5,
            supports_eev INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS telemetry_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            ts TEXT NOT NULL,
            power TEXT NOT NULL,
            mode TEXT NOT NULL,
            set_temperature REAL NOT NULL,
            room_temperature REAL NOT NULL,
            fan_speed TEXT NOT NULL,
            compressor_status TEXT NOT NULL,
            voltage REAL NOT NULL,
            current_amp REAL NOT NULL,
            power_watt REAL NOT NULL,
            energy_kwh REAL NOT NULL,
            wifi_status TEXT NOT NULL,
            rssi INTEGER NOT NULL,
            cloud_status TEXT NOT NULL,
            is_simulated INTEGER NOT NULL DEFAULT 1,
            FOREIGN KEY(device_id) REFERENCES devices(device_id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_telemetry_dev_ts ON telemetry_history(device_id, ts);

        CREATE TABLE IF NOT EXISTS field_tests (
            test_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            serial_number TEXT NOT NULL,
            model TEXT NOT NULL,
            testing_location TEXT NOT NULL,
            test_engineer TEXT NOT NULL,
            installation_date TEXT NOT NULL,
            start_date TEXT NOT NULL,
            end_date TEXT,
            duration_hours REAL NOT NULL DEFAULT 0,
            status TEXT NOT NULL CHECK(status IN ('Not Started', 'In Progress', 'Completed', 'Failed', 'Paused')),
            observations TEXT NOT NULL DEFAULT '',
            documents_json TEXT NOT NULL DEFAULT '[]',
            avg_power_w REAL DEFAULT 1150,
            avg_room_temp REAL DEFAULT 24.8,
            fault_count INTEGER DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS alerts (
            alert_id TEXT PRIMARY KEY,
            device_id TEXT NOT NULL,
            serial_number TEXT NOT NULL,
            alert_type TEXT NOT NULL,
            severity TEXT NOT NULL CHECK(severity IN ('Critical', 'High', 'Medium', 'Low')),
            description TEXT NOT NULL,
            created_at TEXT NOT NULL,
            status TEXT NOT NULL CHECK(status IN ('Active', 'Acknowledged', 'Resolved')),
            acknowledged_by TEXT,
            acknowledged_at TEXT,
            resolved_by TEXT,
            resolved_at TEXT,
            resolution_note TEXT
        );

        CREATE TABLE IF NOT EXISTS config_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            device_id TEXT NOT NULL,
            user_id INTEGER,
            user_email TEXT NOT NULL,
            parameter_name TEXT NOT NULL,
            old_value TEXT NOT NULL,
            new_value TEXT NOT NULL,
            changed_at TEXT NOT NULL
        );
        """
    )
    conn.commit()


def seed_demo_data(conn: sqlite3.Connection, force: bool = False) -> None:
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    count = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
    if count > 0 and not force:
        return

    rng = random.Random(20261206)
    now = datetime.now(timezone.utc).replace(microsecond=0)

    # 1. Seed Users (Admin, R&D Engineer, Viewer)
    demo_users = [
        ("Diwakar (Anarish Admin)", "admin@anarish.io", hash_password("Admin@123"), "Admin", "Anarish IoT Cloud"),
        ("Nav Raj Sharma (AGM-R&D)", "navraj.sharma@ambergroup.in", hash_password("Amber@123"), "R&D Engineer", "Amber Enterprises R&D"),
        ("Nikhil Maheshwari", "nikhil@anarish.io", hash_password("Anarish@123"), "R&D Engineer", "Anarish Solutions"),
        ("R&D Management Viewer", "viewer@ambergroup.in", hash_password("Viewer@123"), "Viewer", "Amber Quality & Ops"),
    ]
    for name, email, pwh, role, dept in demo_users:
        conn.execute(
            """INSERT OR IGNORE INTO users (name, email, password_hash, role, department, status, created_at)
               VALUES (?, ?, ?, ?, ?, 'Active', ?)""",
            (name, email, pwh, role, dept, now.isoformat()),
        )

    # 2. Seed EXACTLY 250 Devices: 218 Online, 32 Offline, 85 Active Testing, 12 Locations
    # First 85 online devices can be active testing (or mixed across online/offline: 80 online + 5 offline = 85)
    online_flags = [True] * 218 + [False] * 32
    rng.shuffle(online_flags)
    # Assign exactly 85 active testing units, favoring online units
    online_indices = [i for i, v in enumerate(online_flags) if v]
    offline_indices = [i for i, v in enumerate(online_flags) if not v]
    testing_set = set(online_indices[:80] + offline_indices[:5])

    device_rows = []
    for idx in range(1, 251):
        i0 = idx - 1
        is_online = online_flags[i0]
        is_testing = 1 if i0 in testing_set else 0
        device_id = f"AMBER_AC_{idx:03d}"
        serial = f"AMBER2026{idx:04d}"
        # Keep index 1 aligned closely with Section 5 sample JSON
        if idx == 1:
            is_online = True
            model_code, capacity, _ = AC_MODELS[1]  # AC_1.5_TON
            loc = TESTING_LOCATIONS[0]
            fw = "v2.4.1"
            hw = "ANR-M1-RevC"
            power_state = "ON"
            mode = "COOL"
            set_t = 24.0
            room_t = 28.0
            fan = "HIGH"
            comp = "ON"
            volt = 230.0
            curr = 5.2
            pwr = 1100.0
            energy = 2.5
            rssi = -55
        else:
            model_code, capacity, _ = AC_MODELS[idx % len(AC_MODELS)]
            loc = TESTING_LOCATIONS[idx % len(TESTING_LOCATIONS)]
            fw = FIRMWARE_VERSIONS[idx % len(FIRMWARE_VERSIONS)]
            hw = HW_VERSIONS[idx % len(HW_VERSIONS)]
            power_state = "ON" if (is_online and idx % 9 != 0) else "OFF"
            modes = ["COOL", "COOL", "COOL", "DRY", "FAN", "AUTO", "HEAT"]
            mode = modes[idx % len(modes)]
            set_t = float(rng.choice([20, 22, 23, 24, 25, 26]))
            room_t = round(set_t + rng.uniform(-0.8, 5.2), 1)
            fan = rng.choice(["LOW", "MEDIUM", "HIGH", "AUTO"])
            comp = "ON" if (power_state == "ON" and mode in ("COOL", "HEAT", "AUTO") and room_t > set_t - 0.3) else "OFF"
            volt = round(rng.uniform(216.0, 242.0), 1)
            if not is_online:
                curr, pwr = 0.0, 0.0
                comp = "OFF"
                power_state = "OFF"
            elif comp == "ON":
                base_a = 4.2 if capacity == "1 Ton" else (5.6 if capacity == "1.5 Ton" else 7.4)
                curr = round(base_a + rng.uniform(-0.6, 1.4), 2)
                pwr = round(volt * curr * 0.94, 0)
            else:
                curr = round(rng.uniform(0.18, 0.35), 2)
                pwr = round(volt * curr * 0.9, 0)
            energy = round(rng.uniform(1.4, 18.6), 2)
            rssi = rng.randint(-78, -42) if is_online else -99

        # Force idx 1 online status cleanly while keeping exact counts 218 / 32
        wifi_st = "connected" if is_online else "disconnected"
        cloud_st = "connected" if is_online else "disconnected"
        if is_online:
            last_comm = (now - timedelta(seconds=rng.randint(2, 45))).isoformat()
            dev_st = "Testing" if is_testing else "Online"
            mqtt_st = "Connected"
        else:
            last_comm = (now - timedelta(minutes=rng.randint(18, 940))).isoformat()
            dev_st = "Offline"
            mqtt_st = "Disconnected"

        device_rows.append((
            device_id,
            serial,
            model_code,
            capacity,
            fw,
            hw,
            f"ANR-IOT-{idx:04d}",
            loc,
            wifi_st,
            cloud_st,
            rssi,
            last_comm,
            dev_st,
            is_testing,
            rng.randint(3600, 864000) if is_online else 0,
            10 if is_testing else 30,
            mqtt_st,
            "Amber_RND_Lab_WiFi" if "Lab" in loc or "Chamber" in loc else "Amber_Field_Site_WiFi",
            "Field Failure" if idx % 4 == 0 else "New Development",
            power_state,
            mode,
            set_t,
            room_t,
            fan,
            comp,
            rng.randint(45, 720) if is_online else 0,
            volt,
            curr,
            pwr,
            energy,
            0 if hw == "ANR-LOG-X1" else 1,
            (now - timedelta(days=rng.randint(15, 90))).isoformat(),
        ))

    # Re-verify exact 218 online / 32 offline if idx==1 flipped
    # Adjust one device if needed
    conn.executemany(
        """INSERT INTO devices (
            device_id, serial_number, model, capacity, firmware_version, hardware_version,
            iot_module_id, testing_location, wifi_status, cloud_status, rssi, last_communication,
            device_status, is_testing, uptime_sec, transmission_interval_sec, mqtt_status, wifi_ssid,
            trial_category, power_state, mode, set_temperature, room_temperature, fan_speed,
            compressor_status, operating_duration_min, voltage, current_amp, power_watt, energy_kwh,
            supports_eev, created_at
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        device_rows,
    )

    # Guarantee exact KPI targets (250 total, 218 online, 32 offline, 85 active testing)
    cur_online = conn.execute("SELECT COUNT(*) FROM devices WHERE cloud_status='connected'").fetchone()[0]
    if cur_online > 218:
        diff = cur_online - 218
        conn.execute(
            f"""UPDATE devices SET wifi_status='disconnected', cloud_status='disconnected',
                device_status='Offline', mqtt_status='Disconnected', rssi=-99
                WHERE device_id IN (SELECT device_id FROM devices WHERE cloud_status='connected' AND device_id!='AMBER_AC_001' LIMIT {diff})"""
        )
    elif cur_online < 218:
        diff = 218 - cur_online
        conn.execute(
            f"""UPDATE devices SET wifi_status='connected', cloud_status='connected',
                device_status=CASE WHEN is_testing=1 THEN 'Testing' ELSE 'Online' END,
                mqtt_status='Connected', rssi=-58
                WHERE device_id IN (SELECT device_id FROM devices WHERE cloud_status='disconnected' LIMIT {diff})"""
        )

    # 3. Seed Historical Telemetry for top 25 showcase devices (hourly across last 30 days + high-res last 6 hours for top 8)
    hist_rows = []
    for idx in range(1, 26):
        dev_id = f"AMBER_AC_{idx:03d}"
        dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (dev_id,)).fetchone()
        base_set = dev["set_temperature"]
        base_v = 230.0
        cum_kwh = 1.0
        # Last 72 hours every 1 hour (72 points) + last 3 hours every 10 min (18 points)
        timestamps = [now - timedelta(hours=h) for h in range(72, 2, -1)]
        timestamps += [now - timedelta(minutes=m) for m in range(180, -1, -10)]
        # Also add daily points back 30 days for monthly view
        timestamps = [now - timedelta(days=d) for d in range(30, 3, -1)] + timestamps

        for step_i, ts_dt in enumerate(timestamps):
            diurnal = math.sin((ts_dt.hour - 6) / 24.0 * 2 * math.pi)
            room_t = round(base_set + 2.2 + 2.4 * max(0, diurnal) + rng.uniform(-0.6, 0.7), 1)
            comp_on = "ON" if (room_t > base_set + 0.4 and (step_i % 7 != 0)) else "OFF"
            pwr_flag = "ON" if (step_i % 19 != 0) else "OFF"
            if pwr_flag == "OFF":
                comp_on = "OFF"
            volt = round(base_v + rng.uniform(-11.0, 9.0), 1)
            if pwr_flag == "OFF":
                curr, pwr = 0.0, 0.0
            elif comp_on == "ON":
                curr = round(4.8 + 0.25 * max(0, room_t - base_set) + rng.uniform(-0.3, 0.4), 2)
                pwr = round(volt * curr * 0.94, 0)
            else:
                curr = round(0.24, 2)
                pwr = round(volt * curr * 0.9, 0)
            cum_kwh = round(cum_kwh + (pwr / 1000.0) * 0.5, 2)
            w_st = "connected" if (step_i % 29 != 0 or dev["cloud_status"] == "connected") else "disconnected"
            rssi = rng.randint(-70, -48) if w_st == "connected" else -99
            hist_rows.append((
                dev_id,
                ts_dt.isoformat(),
                pwr_flag,
                dev["mode"],
                base_set,
                room_t,
                rng.choice(["HIGH", "MEDIUM", "HIGH", "AUTO"]),
                comp_on,
                volt,
                curr,
                pwr,
                cum_kwh,
                w_st,
                rssi,
                w_st,
                1,
            ))

    conn.executemany(
        """INSERT INTO telemetry_history (
            device_id, ts, power, mode, set_temperature, room_temperature, fan_speed,
            compressor_status, voltage, current_amp, power_watt, energy_kwh,
            wifi_status, rssi, cloud_status, is_simulated
        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        hist_rows,
    )

    # 4. Seed 18 Field Testing Sessions
    test_statuses = [
        "In Progress", "In Progress", "In Progress", "In Progress", "In Progress",
        "In Progress", "Completed", "Completed", "Completed", "Completed",
        "Completed", "Not Started", "Not Started", "Not Started", "Failed", "Failed",
        "Paused", "Completed",
    ]
    obs_samples = [
        "Stable cooling pull-down; compressor stabilizes at 58 Hz under 43C ambient.",
        "Evaluating new EEV superheat control algorithm across step load changes.",
        "Intermittent high discharge trip observed during 195V brownout window.",
        "Passed 72-hour continuous endurance cycle inside Rajpura chamber.",
        "Coastal humidity condensate drain & coil frost test under observation.",
        "Pending outdoor thermal probe calibration prior to run initiation.",
        "Inverter IPM heatsink rose above 84C during peak afternoon test.",
        "Baseline EER tracking aligned within 2.5% of lab psychrometric benchmark.",
    ]
    for t_i in range(1, 19):
        dev_id = f"AMBER_AC_{t_i:03d}"
        dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (dev_id,)).fetchone()
        st = test_statuses[t_i - 1]
        inst_dt = (now - timedelta(days=rng.randint(15, 45))).strftime("%Y-%m-%d")
        start_dt = (now - timedelta(days=rng.randint(5, 14))).strftime("%Y-%m-%d")
        end_dt = (now - timedelta(days=rng.randint(0, 3))).strftime("%Y-%m-%d") if st in ("Completed", "Failed") else ""
        dur_h = round(rng.uniform(24, 320), 1) if st != "Not Started" else 0.0
        docs = json.dumps([
            {"name": f"Test_Setup_Checklist_{t_i:02d}.pdf", "uploaded_at": start_dt, "size_kb": 420}
        ])
        conn.execute(
            """INSERT INTO field_tests (
                test_id, device_id, serial_number, model, testing_location, test_engineer,
                installation_date, start_date, end_date, duration_hours, status, observations,
                documents_json, avg_power_w, avg_room_temp, fault_count, created_at
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                f"TST-2026-{t_i:03d}",
                dev_id,
                dev["serial_number"],
                dev["model"],
                dev["testing_location"],
                ENGINEERS[t_i % len(ENGINEERS)],
                inst_dt,
                start_dt,
                end_dt,
                dur_h,
                st,
                obs_samples[t_i % len(obs_samples)],
                docs,
                round(rng.uniform(980, 1480), 1),
                round(rng.uniform(23.5, 26.8), 1),
                2 if st == "Failed" else (1 if t_i % 5 == 0 else 0),
                now.isoformat(),
            ),
        )

    # 5. Seed Alerts: EXACTLY 6 Active Alerts + 10 Historical (Acknowledged / Resolved)
    active_alerts = [
        ("ALT-2026-001", "AMBER_AC_004", "AMBER20260004", "Abnormal Temperature", "Critical",
         "Room/coil delta exceeded limit; discharge thermal trip detected at 46C ambient.", 12, "Active"),
        ("ALT-2026-002", "AMBER_AC_011", "AMBER20260011", "High Power Consumption", "High",
         "Sustained input draw > 1950 W on 1.5T unit under low-voltage condition (192V).", 28, "Active"),
        ("ALT-2026-003", "AMBER_AC_018", "AMBER20260018", "Device Offline", "High",
         "No MQTT heartbeat received for > 45 minutes from Gurugram Field Site.", 47, "Active"),
        ("ALT-2026-004", "AMBER_AC_023", "AMBER20260023", "Wi-Fi Disconnected", "Medium",
         "Wi-Fi RSSI degraded below -85 dBm prior to disconnect; buffering to local flash.", 65, "Active"),
        ("ALT-2026-005", "AMBER_AC_031", "AMBER20260031", "AC Communication Failure", "Critical",
         "UART response timeout between main AC controller PCB and Anarish IoT Module.", 92, "Active"),
        ("ALT-2026-006", "AMBER_AC_044", "AMBER20260044", "Firmware Update Failure", "Low",
         "OTA checksum verification aborted on retry #1; rolled back safely to v2.4.0.", 140, "Active"),
    ]
    for aid, did, ser, atype, sev, desc, mins_ago, st in active_alerts:
        conn.execute(
            """INSERT INTO alerts (alert_id, device_id, serial_number, alert_type, severity, description, created_at, status)
               VALUES (?,?,?,?,?,?,?,?)""",
            (aid, did, ser, atype, sev, desc, (now - timedelta(minutes=mins_ago)).isoformat(), st),
        )

    hist_alerts = [
        ("ALT-2026-007", "AMBER_AC_002", "AMBER20260002", "Cloud Connection Failure", "Medium",
         "Temporary TLS handshake retry after site router reboot.", 320, "Acknowledged"),
        ("ALT-2026-008", "AMBER_AC_007", "AMBER20260007", "IoT Module Failure", "High",
         "Watchdog reset logged on prototype logger board; recovered automatically.", 680, "Resolved"),
        ("ALT-2026-009", "AMBER_AC_012", "AMBER20260012", "Abnormal Temperature", "High",
         "Outdoor condenser coil temperature spiked during blocked-airflow test.", 1120, "Resolved"),
        ("ALT-2026-010", "AMBER_AC_019", "AMBER20260019", "High Power Consumption", "Medium",
         "Startup inrush peak logged during compressor frequency ramp test.", 1640, "Resolved"),
        ("ALT-2026-011", "AMBER_AC_025", "AMBER20260025", "Wi-Fi Disconnected", "Low",
         "Planned laboratory router maintenance window.", 2150, "Resolved"),
        ("ALT-2026-012", "AMBER_AC_036", "AMBER20260036", "Device Offline", "Medium",
         "Mains power breaker tripped at test apartment site.", 2980, "Acknowledged"),
    ]
    for aid, did, ser, atype, sev, desc, mins_ago, st in hist_alerts:
        ack_at = (now - timedelta(minutes=mins_ago - 15)).isoformat()
        res_at = (now - timedelta(minutes=mins_ago - 40)).isoformat() if st == "Resolved" else None
        conn.execute(
            """INSERT INTO alerts (
                alert_id, device_id, serial_number, alert_type, severity, description, created_at, status,
                acknowledged_by, acknowledged_at, resolved_by, resolved_at, resolution_note
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                aid, did, ser, atype, sev, desc,
                (now - timedelta(minutes=mins_ago)).isoformat(), st,
                "navraj.sharma@ambergroup.in", ack_at,
                "admin@anarish.io" if st == "Resolved" else None,
                res_at,
                "Verified field unit recovered normally after inspection." if st == "Resolved" else None,
            ),
        )

    # 6. Seed Configuration Change Audit Logs
    cfg_logs = [
        ("AMBER_AC_001", 2, "navraj.sharma@ambergroup.in", "transmission_interval_sec", "30", "10", (now - timedelta(hours=18)).isoformat()),
        ("AMBER_AC_001", 1, "admin@anarish.io", "firmware_version", "v2.4.0", "v2.4.1", (now - timedelta(days=2)).isoformat()),
        ("AMBER_AC_004", 2, "navraj.sharma@ambergroup.in", "testing_location", "Rajpura Psychrometric Lab", "Delhi NCR - Peak Summer", (now - timedelta(days=4)).isoformat()),
        ("AMBER_AC_011", 1, "admin@anarish.io", "wifi_ssid", "Amber_Lab_Test", "Amber_Field_Site_WiFi", (now - timedelta(days=5)).isoformat()),
    ]
    conn.executemany(
        """INSERT INTO config_history (device_id, user_id, user_email, parameter_name, old_value, new_value, changed_at)
           VALUES (?,?,?,?,?,?,?)""",
        cfg_logs,
    )
    conn.commit()
