"""Threaded HTTP REST API, SSE Live Telemetry Stream, and Static Frontend Server."""
import base64
import json
import mimetypes
import os
import re
import sqlite3
import sys
import threading
import time
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from .auth import authenticate_user, create_user_record, get_session_user, logout_session
from .db import (
    AC_MODELS,
    DEFAULT_DB_PATH,
    FIRMWARE_VERSIONS,
    TESTING_LOCATIONS,
    UPLOAD_DIR,
    get_conn,
    init_schema,
    seed_demo_data,
)
from .exporters import to_csv_bytes, to_excel_bytes, to_pdf_bytes
from .telemetry_sim import TelemetryBroker

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(BASE_DIR, "frontend")

mimetypes.add_type("application/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("image/svg+xml", ".svg")


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def row_to_dict(row: sqlite3.Row | None) -> dict | None:
    if row is None:
        return None
    return {k: row[k] for k in row.keys()}


class DashboardServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address, RequestHandlerClass, db_path=DEFAULT_DB_PATH, start_sim=True):
        self.db_path = db_path
        conn = get_conn(db_path)
        init_schema(conn)
        seed_demo_data(conn)
        conn.close()
        self.broker = TelemetryBroker(db_path)
        if start_sim:
            self.broker.start()
        super().__init__(server_address, RequestHandlerClass)

    def shutdown_cleanly(self):
        self.broker.stop()
        self.shutdown()
        self.server_close()

    def handle_error(self, request, client_address):
        # Ignore routine client keep-alive aborts (WinError 10053/10054)
        _, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionAbortedError, ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class DashboardHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        # Quiet clean logging without stderr noise during tests
        pass

    def _get_conn(self) -> sqlite3.Connection:
        return get_conn(self.server.db_path)

    def _get_token(self, qs: dict | None = None) -> str:
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            return auth[7:].strip()
        if qs and "token" in qs:
            return qs["token"][0]
        return ""

    def _require_user(self, conn: sqlite3.Connection, allowed_roles: tuple[str, ...] | None = None, qs: dict | None = None) -> dict | None:
        token = self._get_token(qs)
        user = get_session_user(conn, token)
        if not user:
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Authentication required"})
            return None
        if allowed_roles and user["role"] not in allowed_roles:
            self._send_json(HTTPStatus.FORBIDDEN, {"error": f"Role '{user['role']}' lacks permission for this action"})
            return None
        return user

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _send_json(self, status: int, payload: dict | list) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, data: bytes, content_type: str, filename: str | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        if filename:
            self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
        self.end_headers()
        self.wfile.write(data)

    # ------------------------------------------------------------------ HTTP VERBS
    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/stream":
            self._handle_sse(qs)
            return

        if path.startswith("/api/"):
            conn = self._get_conn()
            try:
                self._route_get(conn, path, qs)
            finally:
                conn.close()
            return

        self._serve_static(path)

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        conn = self._get_conn()
        try:
            self._route_post(conn, path)
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
        finally:
            conn.close()

    def do_PATCH(self):
        parsed = urlparse(self.path)
        path = parsed.path
        conn = self._get_conn()
        try:
            self._route_patch(conn, path)
        except json.JSONDecodeError:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
        finally:
            conn.close()

    def do_DELETE(self):
        parsed = urlparse(self.path)
        path = parsed.path
        conn = self._get_conn()
        try:
            self._route_delete(conn, path)
        finally:
            conn.close()

    # ------------------------------------------------------------------ STATIC FILES
    def _serve_static(self, path: str) -> None:
        rel = "index.html" if path in ("/", "") else path.lstrip("/")
        safe_path = os.path.normpath(os.path.join(FRONTEND_DIR, rel))
        if not safe_path.startswith(os.path.normpath(FRONTEND_DIR)):
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Forbidden"})
            return
        if not os.path.isfile(safe_path):
            # SPA fallback
            safe_path = os.path.join(FRONTEND_DIR, "index.html")
        ext = os.path.splitext(safe_path)[1].lower()
        if ext == ".js":
            ctype = "application/javascript; charset=utf-8"
        elif ext == ".css":
            ctype = "text/css; charset=utf-8"
        elif ext == ".html":
            ctype = "text/html; charset=utf-8"
        else:
            ctype, _ = mimetypes.guess_type(safe_path)
        with open(safe_path, "rb") as f:
            data = f.read()
        self._send_bytes(HTTPStatus.OK, data, ctype or "application/octet-stream")

    # ------------------------------------------------------------------ SSE STREAM
    def _handle_sse(self, qs: dict) -> None:
        conn = self._get_conn()
        try:
            user = get_session_user(conn, self._get_token(qs))
        finally:
            conn.close()
        if not user:
            self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Authentication required for stream"})
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        q = self.server.broker.subscribe()
        try:
            hello = f"event: connected\ndata: {json.dumps({'demo_data': True, 'user': user['email']})}\n\n"
            self.wfile.write(hello.encode("utf-8"))
            self.wfile.flush()
            while True:
                try:
                    msg = q.get(timeout=12.0)
                except Exception:
                    msg = ": keepalive\n\n"
                self.wfile.write(msg.encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.server.broker.unsubscribe(q)

    # ------------------------------------------------------------------ GET ROUTES
    def _route_get(self, conn: sqlite3.Connection, path: str, qs: dict) -> None:
        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"status": "ok", "demo_data": True, "timestamp": now_iso()})
            return

        if path == "/api/auth/me":
            user = self._require_user(conn, qs=qs)
            if user:
                self._send_json(HTTPStatus.OK, {"user": user})
            return

        if path == "/api/users":
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"), qs=qs)
            if not user:
                return
            rows = conn.execute(
                "SELECT id, name, email, role, department, status, created_at, last_login FROM users ORDER BY id"
            ).fetchall()
            self._send_json(HTTPStatus.OK, {"users": [row_to_dict(r) for r in rows]})
            return

        if path == "/api/overview":
            if not self._require_user(conn, qs=qs):
                return
            self._handle_overview(conn)
            return

        if path == "/api/devices/export":
            if not self._require_user(conn, qs=qs):
                return
            self._handle_devices_export(conn, qs)
            return

        if path == "/api/devices":
            if not self._require_user(conn, qs=qs):
                return
            self._handle_devices_list(conn, qs)
            return

        m = re.match(r"^/api/devices/([^/]+)$", path)
        if m:
            if not self._require_user(conn, qs=qs):
                return
            row = conn.execute("SELECT * FROM devices WHERE device_id=?", (m.group(1),)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
                return
            self._send_json(HTTPStatus.OK, {"demo_data": True, "device": row_to_dict(row)})
            return

        m = re.match(r"^/api/live/([^/]+)$", path)
        if m:
            if not self._require_user(conn, qs=qs):
                return
            self._handle_live_device(conn, m.group(1), qs)
            return

        if path == "/api/analytics/export":
            if not self._require_user(conn, qs=qs):
                return
            self._handle_analytics_export(conn, qs)
            return

        if path == "/api/analytics":
            if not self._require_user(conn, qs=qs):
                return
            self._handle_analytics(conn, qs)
            return

        if path == "/api/tests/compare":
            if not self._require_user(conn, qs=qs):
                return
            rows = conn.execute(
                """SELECT model, COUNT(*) AS test_count,
                          SUM(CASE WHEN status='Completed' THEN 1 ELSE 0 END) AS completed,
                          SUM(CASE WHEN status='Failed' THEN 1 ELSE 0 END) AS failed,
                          ROUND(AVG(duration_hours), 1) AS avg_hours,
                          ROUND(AVG(avg_power_w), 1) AS avg_power_w,
                          ROUND(AVG(avg_room_temp), 1) AS avg_room_temp,
                          SUM(fault_count) AS total_faults
                   FROM field_tests GROUP BY model ORDER BY model"""
            ).fetchall()
            self._send_json(HTTPStatus.OK, {"demo_data": True, "comparison": [row_to_dict(r) for r in rows]})
            return

        if path == "/api/tests":
            if not self._require_user(conn, qs=qs):
                return
            rows = conn.execute("SELECT * FROM field_tests ORDER BY test_id DESC").fetchall()
            items = []
            for r in rows:
                d = row_to_dict(r)
                try:
                    d["documents"] = json.loads(d.get("documents_json") or "[]")
                except Exception:
                    d["documents"] = []
                items.append(d)
            self._send_json(HTTPStatus.OK, {"demo_data": True, "tests": items})
            return

        if path == "/api/alerts":
            if not self._require_user(conn, qs=qs):
                return
            sev = qs.get("severity", [""])[0]
            dev = qs.get("device_id", [""])[0]
            st = qs.get("status", [""])[0]
            cat = qs.get("alert_type", [""])[0]
            clauses, params = [], []
            if sev:
                clauses.append("severity=?")
                params.append(sev)
            if dev:
                clauses.append("(device_id LIKE ? OR serial_number LIKE ?)")
                params.extend([f"%{dev}%", f"%{dev}%"])
            if st:
                clauses.append("status=?")
                params.append(st)
            if cat:
                clauses.append("alert_type=?")
                params.append(cat)
            where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
            rows = conn.execute(f"SELECT * FROM alerts{where} ORDER BY created_at DESC", params).fetchall()
            self._send_json(HTTPStatus.OK, {"demo_data": True, "alerts": [row_to_dict(r) for r in rows]})
            return

        m = re.match(r"^/api/reports/([^/]+)/export$", path)
        if m:
            if not self._require_user(conn, qs=qs):
                return
            self._handle_report_export(conn, m.group(1), qs)
            return

        m = re.match(r"^/api/reports/([^/]+)$", path)
        if m:
            if not self._require_user(conn, qs=qs):
                return
            data = self._build_report_data(conn, m.group(1))
            self._send_json(HTTPStatus.OK, data)
            return

        m = re.match(r"^/api/config/([^/]+)$", path)
        if m:
            if not self._require_user(conn, qs=qs):
                return
            dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (m.group(1),)).fetchone()
            if not dev:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
                return
            hist = conn.execute(
                "SELECT * FROM config_history WHERE device_id=? ORDER BY changed_at DESC LIMIT 50",
                (m.group(1),),
            ).fetchall()
            self._send_json(
                HTTPStatus.OK,
                {
                    "demo_data": True,
                    "device": row_to_dict(dev),
                    "available_firmware": FIRMWARE_VERSIONS,
                    "history": [row_to_dict(h) for h in hist],
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    # ------------------------------------------------------------------ POST ROUTES
    def _route_post(self, conn: sqlite3.Connection, path: str) -> None:
        if path == "/api/auth/login":
            body = self._read_json()
            res = authenticate_user(
                conn,
                body.get("email", ""),
                body.get("password", ""),
                remember_me=bool(body.get("remember_me")),
            )
            if not res:
                self._send_json(HTTPStatus.UNAUTHORIZED, {"error": "Invalid email or password"})
                return
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/auth/logout":
            logout_session(conn, self._get_token())
            self._send_json(HTTPStatus.OK, {"ok": True})
            return

        if path == "/api/auth/forgot-password":
            body = self._read_json()
            email = (body.get("email") or "").strip()
            if not email:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Email required"})
                return
            self._send_json(
                HTTPStatus.OK,
                {"message": f"Password reset workflow simulated for {email}. Contact Admin for credential resets in demo mode."},
            )
            return

        if path == "/api/users":
            user = self._require_user(conn, allowed_roles=("Admin",))
            if not user:
                return
            body = self._read_json()
            try:
                created = create_user_record(
                    conn,
                    body.get("name", ""),
                    body.get("email", ""),
                    body.get("password", "Amber@123"),
                    body.get("role", "Viewer"),
                    body.get("department", "R&D"),
                )
                self._send_json(HTTPStatus.CREATED, {"user": created})
            except sqlite3.IntegrityError:
                self._send_json(HTTPStatus.CONFLICT, {"error": "Email already exists"})
            except ValueError as exc:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": str(exc)})
            return

        if path == "/api/devices":
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            body = self._read_json()
            did = (body.get("device_id") or "").strip()
            ser = (body.get("serial_number") or "").strip()
            if not did or not ser:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "device_id and serial_number are required"})
                return
            try:
                conn.execute(
                    """INSERT INTO devices (
                        device_id, serial_number, model, capacity, firmware_version, hardware_version,
                        iot_module_id, testing_location, wifi_status, cloud_status, rssi, last_communication,
                        device_status, is_testing, uptime_sec, transmission_interval_sec, mqtt_status,
                        wifi_ssid, trial_category, created_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (
                        did,
                        ser,
                        body.get("model", "AC_1.5_TON"),
                        body.get("capacity", "1.5 Ton"),
                        body.get("firmware_version", "v2.4.1"),
                        body.get("hardware_version", "ANR-M1-RevC"),
                        body.get("iot_module_id", f"ANR-IOT-{did[-3:]}"),
                        body.get("testing_location", TESTING_LOCATIONS[0]),
                        body.get("wifi_status", "connected"),
                        body.get("cloud_status", "connected"),
                        -58 if body.get("cloud_status", "connected") == "connected" else -99,
                        now_iso(),
                        body.get("device_status", "Testing" if body.get("is_testing", 1) else "Online"),
                        1 if body.get("is_testing", True) else 0,
                        120,
                        int(body.get("transmission_interval_sec", 10)),
                        "Connected" if body.get("cloud_status", "connected") == "connected" else "Disconnected",
                        body.get("wifi_ssid", "Amber_RND_Lab_WiFi"),
                        body.get("trial_category", "New Development"),
                        now_iso(),
                    ),
                )
                conn.commit()
                row = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
                self._send_json(HTTPStatus.CREATED, {"device": row_to_dict(row)})
            except sqlite3.IntegrityError:
                self._send_json(HTTPStatus.CONFLICT, {"error": "Device ID or Serial Number already exists"})
            return

        if path == "/api/devices/bulk":
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            body = self._read_json()
            items = body.get("devices", [])
            added = 0
            skipped = 0
            for item in items:
                did = (item.get("device_id") or "").strip()
                ser = (item.get("serial_number") or "").strip()
                if not did or not ser:
                    skipped += 1
                    continue
                try:
                    conn.execute(
                        """INSERT INTO devices (
                            device_id, serial_number, model, capacity, firmware_version, hardware_version,
                            iot_module_id, testing_location, wifi_status, cloud_status, rssi,
                            last_communication, device_status, is_testing, created_at
                        ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            did, ser, item.get("model", "AC_1.5_TON"), item.get("capacity", "1.5 Ton"),
                            item.get("firmware_version", "v2.4.1"), "ANR-M1-RevC",
                            item.get("iot_module_id", f"ANR-BULK-{added+1:03d}"),
                            item.get("testing_location", TESTING_LOCATIONS[0]),
                            "connected", "connected", -58, now_iso(), "Testing", 1, now_iso(),
                        ),
                    )
                    added += 1
                except sqlite3.IntegrityError:
                    skipped += 1
            conn.commit()
            self._send_json(HTTPStatus.CREATED, {"added": added, "skipped": skipped})
            return

        if path == "/api/iot/ingest":
            # Accepts Section 5 JSON payload structure
            body = self._read_json()
            did = body.get("device_id")
            if not did:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "device_id is required"})
                return
            conn_info = body.get("connectivity", {})
            ac_info = body.get("ac_status", {})
            elec = body.get("electrical_parameters", {})
            ts = body.get("timestamp") or now_iso()

            existing = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
            if existing:
                conn.execute(
                    """UPDATE devices SET
                       wifi_status=?, cloud_status=?, rssi=?, last_communication=?,
                       power_state=?, mode=?, set_temperature=?, room_temperature=?,
                       fan_speed=?, compressor_status=?, voltage=?, current_amp=?,
                       power_watt=?, energy_kwh=?
                       WHERE device_id=?""",
                    (
                        conn_info.get("wifi_status", existing["wifi_status"]),
                        conn_info.get("cloud_status", existing["cloud_status"]),
                        int(conn_info.get("rssi", existing["rssi"])),
                        ts,
                        ac_info.get("power", existing["power_state"]),
                        ac_info.get("mode", existing["mode"]),
                        float(ac_info.get("set_temperature", existing["set_temperature"])),
                        float(ac_info.get("room_temperature", existing["room_temperature"])),
                        ac_info.get("fan_speed", existing["fan_speed"]),
                        ac_info.get("compressor_status", existing["compressor_status"]),
                        float(elec.get("voltage", existing["voltage"])),
                        float(elec.get("current", existing["current_amp"])),
                        float(elec.get("power", existing["power_watt"])),
                        float(elec.get("energy", existing["energy_kwh"])),
                        did,
                    ),
                )
                conn.execute(
                    """INSERT INTO telemetry_history (
                        device_id, ts, power, mode, set_temperature, room_temperature,
                        fan_speed, compressor_status, voltage, current_amp, power_watt,
                        energy_kwh, wifi_status, rssi, cloud_status, is_simulated
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)""",
                    (
                        did, ts, ac_info.get("power", "ON"), ac_info.get("mode", "COOL"),
                        float(ac_info.get("set_temperature", 24)),
                        float(ac_info.get("room_temperature", 26)),
                        ac_info.get("fan_speed", "HIGH"),
                        ac_info.get("compressor_status", "ON"),
                        float(elec.get("voltage", 230)),
                        float(elec.get("current", 5.0)),
                        float(elec.get("power", 1100)),
                        float(elec.get("energy", 2.5)),
                        conn_info.get("wifi_status", "connected"),
                        int(conn_info.get("rssi", -55)),
                        conn_info.get("cloud_status", "connected"),
                    ),
                )
                conn.commit()
                self.server.broker.publish("telemetry_batch", {"demo_data": False, "timestamp": ts, "updates": [body]})
                self._send_json(HTTPStatus.OK, {"accepted": True, "device_id": did, "timestamp": ts})
            else:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Unknown device_id '{did}'"})
            return

        if path == "/api/tests":
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            body = self._read_json()
            did = body.get("device_id")
            dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
            if not dev:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Valid device_id is required"})
                return
            cnt = conn.execute("SELECT COUNT(*) FROM field_tests").fetchone()[0] + 1
            tid = f"TST-2026-{cnt:03d}"
            start_dt = body.get("start_date") or datetime.now(timezone.utc).strftime("%Y-%m-%d")
            inst_dt = body.get("installation_date") or start_dt
            loc = body.get("testing_location") or dev["testing_location"]
            status = body.get("status", "Not Started")
            conn.execute(
                """INSERT INTO field_tests (
                    test_id, device_id, serial_number, model, testing_location, test_engineer,
                    installation_date, start_date, end_date, duration_hours, status, observations,
                    documents_json, avg_power_w, avg_room_temp, fault_count, created_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    tid, did, dev["serial_number"], dev["model"], loc,
                    body.get("test_engineer", user["name"]), inst_dt, start_dt, "", 0.0,
                    status, body.get("observations", ""), "[]",
                    dev["power_watt"], dev["room_temperature"], 0, now_iso(),
                ),
            )
            conn.execute(
                "UPDATE devices SET is_testing=1, testing_location=?, device_status=CASE WHEN cloud_status='connected' THEN 'Testing' ELSE device_status END WHERE device_id=?",
                (loc, did),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM field_tests WHERE test_id=?", (tid,)).fetchone()
            d = row_to_dict(row)
            d["documents"] = []
            self._send_json(HTTPStatus.CREATED, {"test": d})
            return

        m = re.match(r"^/api/tests/([^/]+)/upload$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            tid = m.group(1)
            row = conn.execute("SELECT * FROM field_tests WHERE test_id=?", (tid,)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Test session not found"})
                return
            body = self._read_json()
            fname = os.path.basename(body.get("filename") or "test_doc.txt")
            content_b64 = body.get("content_base64", "")
            os.makedirs(UPLOAD_DIR, exist_ok=True)
            size_kb = max(1, len(content_b64) // 1365)
            if content_b64:
                try:
                    raw = base64.b64decode(content_b64)
                    size_kb = max(1, round(len(raw) / 1024))
                    with open(os.path.join(UPLOAD_DIR, f"{tid}_{fname}"), "wb") as f:
                        f.write(raw)
                except Exception:
                    pass
            docs = json.loads(row["documents_json"] or "[]")
            docs.append({"name": fname, "uploaded_at": now_iso(), "size_kb": size_kb, "uploaded_by": user["email"]})
            conn.execute("UPDATE field_tests SET documents_json=? WHERE test_id=?", (json.dumps(docs), tid))
            conn.commit()
            self._send_json(HTTPStatus.OK, {"documents": docs})
            return

        m = re.match(r"^/api/alerts/([^/]+)/acknowledge$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            conn.execute(
                "UPDATE alerts SET status='Acknowledged', acknowledged_by=?, acknowledged_at=? WHERE alert_id=? AND status='Active'",
                (user["email"], now_iso(), m.group(1)),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM alerts WHERE alert_id=?", (m.group(1),)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Alert not found"})
                return
            self._send_json(HTTPStatus.OK, {"alert": row_to_dict(row)})
            return

        m = re.match(r"^/api/alerts/([^/]+)/resolve$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            body = self._read_json()
            note = body.get("resolution_note", "Resolved via R&D Dashboard")
            ts = now_iso()
            conn.execute(
                """UPDATE alerts SET status='Resolved',
                   acknowledged_by=COALESCE(acknowledged_by, ?),
                   acknowledged_at=COALESCE(acknowledged_at, ?),
                   resolved_by=?, resolved_at=?, resolution_note=?
                   WHERE alert_id=?""",
                (user["email"], ts, user["email"], ts, note, m.group(1)),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM alerts WHERE alert_id=?", (m.group(1),)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Alert not found"})
                return
            self._send_json(HTTPStatus.OK, {"alert": row_to_dict(row)})
            return

        m = re.match(r"^/api/config/([^/]+)/ota$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            did = m.group(1)
            dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
            if not dev:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
                return
            body = self._read_json()
            target_fw = body.get("firmware_version") or FIRMWARE_VERSIONS[0]
            old_fw = dev["firmware_version"]
            ts = now_iso()
            conn.execute("UPDATE devices SET firmware_version=? WHERE device_id=?", (target_fw, did))
            conn.execute(
                """INSERT INTO config_history (device_id, user_id, user_email, parameter_name, old_value, new_value, changed_at)
                   VALUES (?,?,?,?,?,?,?)""",
                (did, user["id"], user["email"], "ota_firmware_update", old_fw, target_fw, ts),
            )
            conn.commit()
            self._send_json(HTTPStatus.OK, {"ok": True, "old_version": old_fw, "new_version": target_fw, "timestamp": ts})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    # ------------------------------------------------------------------ PATCH ROUTES
    def _route_patch(self, conn: sqlite3.Connection, path: str) -> None:
        m = re.match(r"^/api/users/(\d+)$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin",))
            if not user:
                return
            uid = int(m.group(1))
            body = self._read_json()
            if "role" in body and body["role"] in ("Admin", "R&D Engineer", "Viewer"):
                conn.execute("UPDATE users SET role=? WHERE id=?", (body["role"], uid))
            if "status" in body and body["status"] in ("Active", "Inactive"):
                conn.execute("UPDATE users SET status=? WHERE id=?", (body["status"], uid))
            conn.commit()
            row = conn.execute(
                "SELECT id, name, email, role, department, status, created_at, last_login FROM users WHERE id=?", (uid,)
            ).fetchone()
            self._send_json(HTTPStatus.OK, {"user": row_to_dict(row)})
            return

        m = re.match(r"^/api/devices/([^/]+)$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            did = m.group(1)
            body = self._read_json()
            allowed = [
                "serial_number", "model", "capacity", "firmware_version", "hardware_version",
                "iot_module_id", "testing_location", "wifi_status", "cloud_status",
                "device_status", "is_testing", "trial_category",
            ]
            sets, params = [], []
            for k in allowed:
                if k in body:
                    sets.append(f"{k}=?")
                    params.append(body[k])
            if sets:
                params.append(did)
                conn.execute(f"UPDATE devices SET {', '.join(sets)} WHERE device_id=?", params)
                conn.commit()
            row = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
                return
            self._send_json(HTTPStatus.OK, {"device": row_to_dict(row)})
            return

        m = re.match(r"^/api/tests/([^/]+)$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            tid = m.group(1)
            body = self._read_json()
            row = conn.execute("SELECT * FROM field_tests WHERE test_id=?", (tid,)).fetchone()
            if not row:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Test not found"})
                return
            status = body.get("status", row["status"])
            obs = body.get("observations", row["observations"])
            end_dt = body.get("end_date", row["end_date"])
            if status in ("Completed", "Failed") and not end_dt:
                end_dt = datetime.now(timezone.utc).strftime("%Y-%m-%d")
            dur = float(body.get("duration_hours", row["duration_hours"]))
            if status in ("In Progress", "Completed") and dur == 0:
                dur = 4.5
            conn.execute(
                """UPDATE field_tests SET status=?, observations=?, end_date=?, duration_hours=?,
                   testing_location=?, test_engineer=? WHERE test_id=?""",
                (
                    status,
                    obs,
                    end_dt,
                    dur,
                    body.get("testing_location", row["testing_location"]),
                    body.get("test_engineer", row["test_engineer"]),
                    tid,
                ),
            )
            conn.commit()
            updated = row_to_dict(conn.execute("SELECT * FROM field_tests WHERE test_id=?", (tid,)).fetchone())
            updated["documents"] = json.loads(updated.get("documents_json") or "[]")
            self._send_json(HTTPStatus.OK, {"test": updated})
            return

        m = re.match(r"^/api/config/([^/]+)$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            did = m.group(1)
            dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
            if not dev:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
                return
            body = self._read_json()
            tracked = [
                "wifi_ssid", "transmission_interval_sec", "mqtt_status",
                "testing_location", "firmware_version", "hardware_version",
            ]
            ts = now_iso()
            for field in tracked:
                if field in body and str(body[field]) != str(dev[field]):
                    conn.execute(f"UPDATE devices SET {field}=? WHERE device_id=?", (body[field], did))
                    conn.execute(
                        """INSERT INTO config_history (device_id, user_id, user_email, parameter_name, old_value, new_value, changed_at)
                           VALUES (?,?,?,?,?,?,?)""",
                        (did, user["id"], user["email"], field, str(dev[field]), str(body[field]), ts),
                    )
            conn.commit()
            updated = conn.execute("SELECT * FROM devices WHERE device_id=?", (did,)).fetchone()
            hist = conn.execute(
                "SELECT * FROM config_history WHERE device_id=? ORDER BY changed_at DESC LIMIT 50", (did,)
            ).fetchall()
            self._send_json(
                HTTPStatus.OK,
                {"device": row_to_dict(updated), "history": [row_to_dict(h) for h in hist]},
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    # ------------------------------------------------------------------ DELETE ROUTES
    def _route_delete(self, conn: sqlite3.Connection, path: str) -> None:
        m = re.match(r"^/api/devices/([^/]+)$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin", "R&D Engineer"))
            if not user:
                return
            cur = conn.execute("DELETE FROM devices WHERE device_id=?", (m.group(1),))
            conn.commit()
            if cur.rowcount == 0:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
                return
            self._send_json(HTTPStatus.OK, {"deleted": m.group(1)})
            return

        m = re.match(r"^/api/users/(\d+)$", path)
        if m:
            user = self._require_user(conn, allowed_roles=("Admin",))
            if not user:
                return
            uid = int(m.group(1))
            if uid == user["id"]:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Cannot delete your own active session account"})
                return
            conn.execute("DELETE FROM users WHERE id=?", (uid,))
            conn.commit()
            self._send_json(HTTPStatus.OK, {"deleted": uid})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "Endpoint not found"})

    # ------------------------------------------------------------------ DATA HANDLERS
    def _handle_overview(self, conn: sqlite3.Connection) -> None:
        total = conn.execute("SELECT COUNT(*) FROM devices").fetchone()[0]
        online = conn.execute("SELECT COUNT(*) FROM devices WHERE cloud_status='connected'").fetchone()[0]
        offline = total - online
        testing = conn.execute("SELECT COUNT(*) FROM devices WHERE is_testing=1").fetchone()[0]
        locs = conn.execute("SELECT COUNT(DISTINCT testing_location) FROM devices").fetchone()[0]
        active_alerts = conn.execute("SELECT COUNT(*) FROM alerts WHERE status='Active'").fetchone()[0]

        op_rows = conn.execute(
            """SELECT mode, COUNT(*) AS cnt FROM devices
               WHERE cloud_status='connected' AND power_state='ON'
               GROUP BY mode ORDER BY cnt DESC"""
        ).fetchall()
        off_idle = conn.execute(
            "SELECT COUNT(*) FROM devices WHERE cloud_status='connected' AND power_state='OFF'"
        ).fetchone()[0]
        op_status = [{"label": r["mode"], "count": r["cnt"]} for r in op_rows]
        op_status.append({"label": "STANDBY/OFF", "count": off_idle})

        # 7-day daily device activity summary (derived cleanly around current fleet numbers)
        now = datetime.now(timezone.utc)
        daily_activity = []
        for d_off in range(6, -1, -1):
            day_str = (now - timedelta(days=d_off)).strftime("%b %d")
            online_d = max(180, online - (d_off % 3) * 4 - (1 if d_off == 4 else 0))
            testing_d = max(60, testing - (d_off % 4) * 3)
            daily_activity.append({"day": day_str, "online": online_d, "testing": testing_d, "offline": total - online_d})

        recent_alerts = [
            row_to_dict(r)
            for r in conn.execute("SELECT * FROM alerts ORDER BY created_at DESC LIMIT 6").fetchall()
        ]
        recent_devices = [
            row_to_dict(r)
            for r in conn.execute(
                "SELECT * FROM devices WHERE cloud_status='connected' ORDER BY last_communication DESC LIMIT 8"
            ).fetchall()
        ]
        test_summary_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM field_tests GROUP BY status"
        ).fetchall()
        device_sample = [
            row_to_dict(r)
            for r in conn.execute("SELECT * FROM devices ORDER BY device_id LIMIT 12").fetchall()
        ]

        self._send_json(
            HTTPStatus.OK,
            {
                "demo_data": True,
                "kpis": {
                    "total_devices": total,
                    "online_devices": online,
                    "offline_devices": offline,
                    "active_testing": testing,
                    "testing_locations": locs,
                    "active_alerts": active_alerts,
                },
                "connectivity_pie": [
                    {"label": "Online", "count": online, "color": "#10B981"},
                    {"label": "Offline", "count": offline, "color": "#EF4444"},
                ],
                "operational_status": op_status,
                "daily_activity": daily_activity,
                "recent_alerts": recent_alerts,
                "recent_devices": recent_devices,
                "testing_summary": [row_to_dict(r) for r in test_summary_rows],
                "device_table_preview": device_sample,
            },
        )

    def _query_devices(self, conn: sqlite3.Connection, qs: dict):
        search = qs.get("search", [""])[0].strip()
        model = qs.get("model", [""])[0].strip()
        status = qs.get("status", [""])[0].strip()
        location = qs.get("location", [""])[0].strip()
        capacity = qs.get("capacity", [""])[0].strip()
        clauses, params = [], []
        if search:
            clauses.append("(device_id LIKE ? OR serial_number LIKE ? OR iot_module_id LIKE ? OR testing_location LIKE ?)")
            s = f"%{search}%"
            params.extend([s, s, s, s])
        if model:
            clauses.append("model=?")
            params.append(model)
        if capacity:
            clauses.append("capacity=?")
            params.append(capacity)
        if location:
            clauses.append("testing_location=?")
            params.append(location)
        if status == "online":
            clauses.append("cloud_status='connected'")
        elif status == "offline":
            clauses.append("cloud_status='disconnected'")
        elif status == "testing":
            clauses.append("is_testing=1")
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        return where, params

    def _handle_devices_list(self, conn: sqlite3.Connection, qs: dict) -> None:
        where, params = self._query_devices(conn, qs)
        page = max(1, int(qs.get("page", ["1"])[0]))
        page_size = min(100, max(5, int(qs.get("page_size", ["15"])[0])))
        total = conn.execute(f"SELECT COUNT(*) FROM devices{where}", params).fetchone()[0]
        offset = (page - 1) * page_size
        rows = conn.execute(
            f"SELECT * FROM devices{where} ORDER BY device_id LIMIT ? OFFSET ?",
            params + [page_size, offset],
        ).fetchall()
        models = [r[0] for r in conn.execute("SELECT DISTINCT model FROM devices ORDER BY model").fetchall()]
        locs = [r[0] for r in conn.execute("SELECT DISTINCT testing_location FROM devices ORDER BY testing_location").fetchall()]
        self._send_json(
            HTTPStatus.OK,
            {
                "demo_data": True,
                "devices": [row_to_dict(r) for r in rows],
                "total": total,
                "page": page,
                "page_size": page_size,
                "total_pages": max(1, (total + page_size - 1) // page_size),
                "filters": {"models": models, "locations": locs},
            },
        )

    def _handle_devices_export(self, conn: sqlite3.Connection, qs: dict) -> None:
        where, params = self._query_devices(conn, qs)
        rows = conn.execute(f"SELECT * FROM devices{where} ORDER BY device_id", params).fetchall()
        fmt = qs.get("format", ["csv"])[0].lower()
        headers = [
            "Device ID", "Serial Number", "AC Model", "Capacity", "Firmware",
            "IoT Module ID", "Testing Location", "Wi-Fi Status", "Cloud Status",
            "Last Communication", "Device Status",
        ]
        data_rows = [
            [
                r["device_id"], r["serial_number"], r["model"], r["capacity"],
                r["firmware_version"], r["iot_module_id"], r["testing_location"],
                r["wifi_status"], r["cloud_status"], r["last_communication"], r["device_status"],
            ]
            for r in rows
        ]
        if fmt == "xlsx":
            blob = to_excel_bytes("Device Inventory Export (DEMO DATA)", f"Total exported units: {len(data_rows)}", headers, data_rows)
            self._send_bytes(
                HTTPStatus.OK, blob,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                "amber_iot_devices.xlsx",
            )
        else:
            blob = to_csv_bytes(headers, data_rows)
            self._send_bytes(HTTPStatus.OK, blob, "text/csv; charset=utf-8", "amber_iot_devices.csv")

    def _handle_live_device(self, conn: sqlite3.Connection, device_id: str, qs: dict) -> None:
        dev = conn.execute("SELECT * FROM devices WHERE device_id=?", (device_id,)).fetchone()
        if not dev:
            self._send_json(HTTPStatus.NOT_FOUND, {"error": "Device not found"})
            return
        rng_label = qs.get("range", ["6h"])[0]
        hours_map = {"15m": 0.25, "1h": 1, "6h": 6, "24h": 24, "7d": 168}
        hours = hours_map.get(rng_label, 6)
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        hist = conn.execute(
            "SELECT * FROM telemetry_history WHERE device_id=? AND ts>=? ORDER BY ts ASC",
            (device_id, cutoff),
        ).fetchall()
        if not hist:
            # Fallback to latest points for devices without deep seed history
            hist = conn.execute(
                "SELECT * FROM telemetry_history WHERE device_id=? ORDER BY ts DESC LIMIT 30",
                (device_id,),
            ).fetchall()[::-1]

        is_online = dev["cloud_status"] == "connected"
        live_tag = "LIVE (SIMULATED)" if is_online else "HISTORICAL (OFFLINE)"

        # Explicitly declare availability per Section 4 requirement
        parameters = {
            "operating": [
                {"key": "power", "label": "AC Power", "value": dev["power_state"], "status": live_tag},
                {"key": "mode", "label": "Operating Mode", "value": dev["mode"], "status": live_tag},
                {"key": "set_temperature", "label": "Set Temperature", "value": f"{dev['set_temperature']} °C", "status": live_tag},
                {"key": "room_temperature", "label": "Room Temperature", "value": f"{dev['room_temperature']} °C", "status": live_tag},
                {"key": "fan_speed", "label": "Indoor Fan Speed", "value": dev["fan_speed"], "status": live_tag},
                {"key": "compressor_status", "label": "Compressor Status", "value": dev["compressor_status"], "status": live_tag},
                {"key": "operating_duration", "label": "Operating Duration", "value": f"{dev['operating_duration_min']} min", "status": "HISTORICAL"},
                {
                    "key": "eev_steps",
                    "label": "EEV Valve Position",
                    "value": "240 steps" if dev["supports_eev"] else "N/A",
                    "status": live_tag if dev["supports_eev"] else "UNAVAILABLE",
                    "note": "" if dev["supports_eev"] else "Not exposed by legacy logger hardware",
                },
            ],
            "electrical": [
                {"key": "voltage", "label": "Input Voltage", "value": f"{dev['voltage']} V", "status": live_tag},
                {"key": "current", "label": "Current Consumption", "value": f"{dev['current_amp']} A", "status": live_tag},
                {"key": "power", "label": "Power Consumption", "value": f"{int(dev['power_watt'])} W", "status": live_tag},
                {"key": "energy", "label": "Energy Consumption", "value": f"{dev['energy_kwh']} kWh", "status": "HISTORICAL"},
                {"key": "refrigerant_pressure", "label": "Suction Line Pressure", "value": "N/A", "status": "UNAVAILABLE", "note": "Requires optional external pressure transducer"},
            ],
            "connectivity": [
                {"key": "wifi_status", "label": "Wi-Fi Status", "value": dev["wifi_status"].upper(), "status": live_tag},
                {"key": "rssi", "label": "Wi-Fi Signal Strength (RSSI)", "value": f"{dev['rssi']} dBm", "status": live_tag},
                {"key": "cloud_status", "label": "Cloud Connection Status", "value": dev["cloud_status"].upper(), "status": live_tag},
                {"key": "firmware", "label": "IoT Module Firmware", "value": dev["firmware_version"], "status": "LIVE (SIMULATED)" if is_online else "HISTORICAL"},
                {"key": "uptime", "label": "Device Uptime", "value": f"{round(dev['uptime_sec'] / 3600, 1)} hrs", "status": live_tag},
                {"key": "last_data", "label": "Last Data Received", "value": dev["last_communication"], "status": "HISTORICAL"},
            ],
        }

        sample_json = {
            "device_id": dev["device_id"],
            "serial_number": dev["serial_number"],
            "model": dev["model"],
            "timestamp": dev["last_communication"],
            "connectivity": {
                "wifi_status": dev["wifi_status"],
                "rssi": dev["rssi"],
                "cloud_status": dev["cloud_status"],
            },
            "ac_status": {
                "power": dev["power_state"],
                "mode": dev["mode"],
                "set_temperature": dev["set_temperature"],
                "room_temperature": dev["room_temperature"],
                "fan_speed": dev["fan_speed"],
                "compressor_status": dev["compressor_status"],
            },
            "electrical_parameters": {
                "voltage": dev["voltage"],
                "current": dev["current_amp"],
                "power": dev["power_watt"],
                "energy": dev["energy_kwh"],
            },
        }

        self._send_json(
            HTTPStatus.OK,
            {
                "demo_data": True,
                "device": row_to_dict(dev),
                "parameters": parameters,
                "series": [row_to_dict(h) for h in hist],
                "sample_json": sample_json,
            },
        )

    def _query_analytics_rows(self, conn: sqlite3.Connection, qs: dict):
        device_id = qs.get("device_id", ["AMBER_AC_001"])[0]
        compare_id = qs.get("compare_device_id", [""])[0]
        model = qs.get("model", [""])[0]
        location = qs.get("location", [""])[0]
        start_date = qs.get("start_date", [""])[0]
        end_date = qs.get("end_date", [""])[0]
        view = qs.get("view", ["hourly"])[0]

        if not device_id and (model or location):
            clauses, params = [], []
            if model:
                clauses.append("model=?")
                params.append(model)
            if location:
                clauses.append("testing_location=?")
                params.append(location)
            pick = conn.execute(f"SELECT device_id FROM devices WHERE {' AND '.join(clauses)} LIMIT 1", params).fetchone()
            device_id = pick["device_id"] if pick else "AMBER_AC_001"

        def fetch_series(did: str):
            clauses = ["device_id=?"]
            params = [did]
            if start_date:
                clauses.append("ts>=?")
                params.append(start_date)
            if end_date:
                clauses.append("ts<=?")
                params.append(end_date + "T23:59:59Z")
            rows = conn.execute(
                f"SELECT * FROM telemetry_history WHERE {' AND '.join(clauses)} ORDER BY ts ASC", params
            ).fetchall()
            # Fallback if synthetic device has no rows yet
            if not rows:
                rows = conn.execute(
                    "SELECT * FROM telemetry_history WHERE device_id='AMBER_AC_001' ORDER BY ts ASC"
                ).fetchall()
            dicts = [row_to_dict(r) for r in rows]
            return self._aggregate_series(dicts, view)

        primary = fetch_series(device_id)
        comparison = fetch_series(compare_id) if compare_id else []
        return device_id, compare_id, view, primary, comparison

    def _aggregate_series(self, rows: list[dict], view: str) -> list[dict]:
        if view == "hourly":
            return rows[-72:]
        buckets: dict[str, list[dict]] = {}
        for r in rows:
            dt = datetime.fromisoformat(r["ts"].replace("Z", "+00:00"))
            if view == "daily":
                key = dt.strftime("%Y-%m-%d")
            elif view == "weekly":
                iso = dt.isocalendar()
                key = f"{iso.year}-W{iso.week:02d}"
            else:
                key = dt.strftime("%Y-%m")
            buckets.setdefault(key, []).append(r)

        agg = []
        for k, grp in buckets.items():
            n = len(grp)
            comp_on_pct = round(100.0 * sum(1 for g in grp if g["compressor_status"] == "ON") / n, 1)
            power_on_pct = round(100.0 * sum(1 for g in grp if g["power"] == "ON") / n, 1)
            wifi_ok_pct = round(100.0 * sum(1 for g in grp if g["wifi_status"] == "connected") / n, 1)
            fan_map = {"LOW": 1, "MEDIUM": 2, "HIGH": 3, "AUTO": 2}
            avg_fan = round(sum(fan_map.get(g["fan_speed"], 2) for g in grp) / n, 1)
            agg.append({
                "ts": k,
                "room_temperature": round(sum(g["room_temperature"] for g in grp) / n, 1),
                "set_temperature": round(sum(g["set_temperature"] for g in grp) / n, 1),
                "power_watt": round(sum(g["power_watt"] for g in grp) / n, 1),
                "current_amp": round(sum(g["current_amp"] for g in grp) / n, 2),
                "voltage": round(sum(g["voltage"] for g in grp) / n, 1),
                "compressor_status": "ON" if comp_on_pct >= 50 else "OFF",
                "compressor_duty_pct": comp_on_pct,
                "power": "ON" if power_on_pct >= 50 else "OFF",
                "ac_on_hours": round(power_on_pct / 100.0 * (24 if view == "daily" else 168), 1),
                "fan_speed": grp[-1]["fan_speed"],
                "fan_level": avg_fan,
                "wifi_status": "connected" if wifi_ok_pct >= 80 else "disconnected",
                "wifi_uptime_pct": wifi_ok_pct,
                "rssi": round(sum(g["rssi"] for g in grp) / n, 0),
            })
        return agg

    def _handle_analytics(self, conn: sqlite3.Connection, qs: dict) -> None:
        did, cid, view, primary, comparison = self._query_analytics_rows(conn, qs)
        devices_meta = [
            row_to_dict(r)
            for r in conn.execute(
                "SELECT device_id, serial_number, model, capacity, testing_location FROM devices ORDER BY device_id LIMIT 50"
            ).fetchall()
        ]
        self._send_json(
            HTTPStatus.OK,
            {
                "demo_data": True,
                "device_id": did,
                "compare_device_id": cid,
                "view": view,
                "series": primary,
                "compare_series": comparison,
                "devices_options": devices_meta,
                "models": [m[0] for m in AC_MODELS],
                "locations": TESTING_LOCATIONS,
            },
        )

    def _handle_analytics_export(self, conn: sqlite3.Connection, qs: dict) -> None:
        did, _, view, primary, _ = self._query_analytics_rows(conn, qs)
        fmt = qs.get("format", ["csv"])[0].lower()
        headers = [
            "Timestamp", "Room Temp (C)", "Set Temp (C)", "Power (W)", "Current (A)",
            "Voltage (V)", "Compressor", "AC Power", "Fan Speed", "Wi-Fi Status", "RSSI (dBm)",
        ]
        rows = [
            [
                r["ts"], r["room_temperature"], r["set_temperature"], r["power_watt"], r["current_amp"],
                r.get("voltage", 230), r["compressor_status"], r["power"], r["fan_speed"],
                r["wifi_status"], r["rssi"],
            ]
            for r in primary
        ]
        if fmt == "xlsx":
            blob = to_excel_bytes(f"Historical Analytics — {did} ({view})", "DEMO DATA", headers, rows)
            self._send_bytes(
                HTTPStatus.OK, blob,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                f"amber_analytics_{did}_{view}.xlsx",
            )
        else:
            blob = to_csv_bytes(headers, rows)
            self._send_bytes(HTTPStatus.OK, blob, "text/csv; charset=utf-8", f"amber_analytics_{did}_{view}.csv")

    def _build_report_data(self, conn: sqlite3.Connection, report_type: str) -> dict:
        if report_type in ("daily", "weekly", "monthly"):
            label_map = {
                "daily": "Daily AC Performance Report",
                "weekly": "Weekly AC Performance Report",
                "monthly": "Monthly AC Performance Report",
            }
            rows = conn.execute(
                """SELECT model, COUNT(*) AS units,
                          ROUND(AVG(room_temperature), 1) AS avg_room_c,
                          ROUND(AVG(set_temperature), 1) AS avg_set_c,
                          ROUND(AVG(power_watt), 0) AS avg_power_w,
                          ROUND(SUM(energy_kwh), 1) AS total_kwh
                   FROM devices WHERE cloud_status='connected' GROUP BY model ORDER BY model"""
            ).fetchall()
            headers = ["AC Model", "Active Units", "Avg Room Temp (C)", "Avg Set Temp (C)", "Avg Power (W)", "Total Energy (kWh)"]
            table_rows = [[r["model"], r["units"], r["avg_room_c"], r["avg_set_c"], r["avg_power_w"], r["total_kwh"]] for r in rows]
            chart = [{"label": r["model"], "value": r["avg_power_w"]} for r in rows]
            summary = [
                f"Report Period Scope: {label_map[report_type]} (Simulated Demo Telemetry)",
                f"Total Connected Units Evaluated: {sum(r['units'] for r in rows)}",
                "Cooling performance remains within +/- 1.5°C of target setpoints across active lab and field cohorts.",
            ]
            return {"demo_data": True, "type": report_type, "title": label_map[report_type], "headers": headers, "rows": table_rows, "chart": chart, "summary": summary}

        if report_type == "connectivity":
            rows = conn.execute(
                """SELECT testing_location, COUNT(*) AS total,
                          SUM(CASE WHEN cloud_status='connected' THEN 1 ELSE 0 END) AS online,
                          SUM(CASE WHEN cloud_status='disconnected' THEN 1 ELSE 0 END) AS offline,
                          ROUND(AVG(CASE WHEN rssi > -95 THEN rssi END), 1) AS avg_rssi
                   FROM devices GROUP BY testing_location ORDER BY total DESC"""
            ).fetchall()
            headers = ["Testing Location", "Total Units", "Online", "Offline", "Uptime %", "Avg RSSI (dBm)"]
            table_rows = [
                [r["testing_location"], r["total"], r["online"], r["offline"], round(100.0 * r["online"] / r["total"], 1), r["avg_rssi"] or -99]
                for r in rows
            ]
            chart = [{"label": r["testing_location"][:16], "value": round(100.0 * r["online"] / r["total"], 1)} for r in rows]
            summary = ["Fleet-wide connectivity across 12 locations averages 87.2% online in demonstration dataset."]
            return {"demo_data": True, "type": report_type, "title": "Device Connectivity Report", "headers": headers, "rows": table_rows, "chart": chart, "summary": summary}

        if report_type == "energy":
            rows = conn.execute(
                """SELECT capacity, COUNT(*) AS units, ROUND(AVG(power_watt), 0) AS avg_w,
                          ROUND(AVG(current_amp), 2) AS avg_a, ROUND(SUM(energy_kwh), 1) AS total_kwh
                   FROM devices GROUP BY capacity ORDER BY capacity"""
            ).fetchall()
            headers = ["Capacity", "Unit Count", "Avg Power (W)", "Avg Current (A)", "Cumulative Energy (kWh)"]
            table_rows = [[r["capacity"], r["units"], r["avg_w"], r["avg_a"], r["total_kwh"]] for r in rows]
            chart = [{"label": r["capacity"], "value": r["total_kwh"]} for r in rows]
            summary = ["1.5 Ton inverter units represent the highest cumulative trial energy footprint."]
            return {"demo_data": True, "type": report_type, "title": "Energy Consumption Report", "headers": headers, "rows": table_rows, "chart": chart, "summary": summary}

        if report_type == "compressor":
            rows = conn.execute(
                """SELECT model,
                          SUM(CASE WHEN compressor_status='ON' THEN 1 ELSE 0 END) AS comp_on,
                          SUM(CASE WHEN compressor_status='OFF' THEN 1 ELSE 0 END) AS comp_off,
                          ROUND(AVG(operating_duration_min), 0) AS avg_run_min,
                          ROUND(AVG(voltage), 1) AS avg_v
                   FROM devices GROUP BY model"""
            ).fetchall()
            headers = ["AC Model", "Compressor ON", "Compressor OFF", "Avg Run Duration (min)", "Avg Voltage (V)"]
            table_rows = [[r["model"], r["comp_on"], r["comp_off"], r["avg_run_min"], r["avg_v"]] for r in rows]
            chart = [{"label": r["model"], "value": r["comp_on"]} for r in rows]
            summary = ["Compressor cycling ratio correlates directly with outdoor summer ambient thermal load."]
            return {"demo_data": True, "type": report_type, "title": "Compressor Performance Report", "headers": headers, "rows": table_rows, "chart": chart, "summary": summary}

        if report_type == "field_testing":
            rows = conn.execute("SELECT * FROM field_tests ORDER BY test_id").fetchall()
            headers = ["Test ID", "Serial Number", "AC Model", "Location", "Engineer", "Duration (hrs)", "Status", "Observations"]
            table_rows = [
                [r["test_id"], r["serial_number"], r["model"], r["testing_location"], r["test_engineer"], r["duration_hours"], r["status"], r["observations"]]
                for r in rows
            ]
            st_counts = conn.execute("SELECT status, COUNT(*) AS cnt FROM field_tests GROUP BY status").fetchall()
            chart = [{"label": r["status"], "value": r["cnt"]} for r in st_counts]
            summary = [f"Total Managed Test Sessions: {len(rows)} across lab chambers and field trial cities."]
            return {"demo_data": True, "type": report_type, "title": "Field Testing Report", "headers": headers, "rows": table_rows, "chart": chart, "summary": summary}

        # model_comparison
        rows = conn.execute(
            """SELECT model, capacity, COUNT(*) AS units,
                      ROUND(AVG(room_temperature - set_temperature), 2) AS avg_temp_delta,
                      ROUND(AVG(power_watt), 0) AS avg_power_w,
                      ROUND(AVG(energy_kwh), 2) AS avg_kwh
               FROM devices GROUP BY model, capacity ORDER BY model"""
        ).fetchall()
        headers = ["AC Model", "Capacity", "Units", "Avg Temp Delta (C)", "Avg Power (W)", "Avg Energy (kWh)"]
        table_rows = [[r["model"], r["capacity"], r["units"], r["avg_temp_delta"], r["avg_power_w"], r["avg_kwh"]] for r in rows]
        chart = [{"label": r["model"], "value": r["avg_power_w"]} for r in rows]
        summary = ["Cross-model comparison highlighting thermal pull-down delta vs. power draw."]
        return {"demo_data": True, "type": "model_comparison", "title": "Model-wise Comparison Report", "headers": headers, "rows": table_rows, "chart": chart, "summary": summary}

    def _handle_report_export(self, conn: sqlite3.Connection, report_type: str, qs: dict) -> None:
        rep = self._build_report_data(conn, report_type)
        fmt = qs.get("format", ["pdf"])[0].lower()
        title = rep["title"]
        if fmt == "csv":
            blob = to_csv_bytes(rep["headers"], rep["rows"])
            self._send_bytes(HTTPStatus.OK, blob, "text/csv; charset=utf-8", f"amber_{report_type}_report.csv")
        elif fmt == "xlsx":
            blob = to_excel_bytes(title, "Anarish IoT — Amber Group R&D (DEMO DATA)", rep["headers"], rep["rows"])
            self._send_bytes(
                HTTPStatus.OK, blob,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                f"amber_{report_type}_report.xlsx",
            )
        else:
            blob = to_pdf_bytes(title, "Amber Group AC R&D Field Testing Analytics", rep["headers"], rep["rows"], rep["summary"])
            self._send_bytes(HTTPStatus.OK, blob, "application/pdf", f"amber_{report_type}_report.pdf")


def run_server(host: str = "127.0.0.1", port: int = 8080, db_path: str = DEFAULT_DB_PATH) -> None:
    srv = DashboardServer((host, port), DashboardHandler, db_path=db_path, start_sim=True)
    print(f"Anarish IoT — Amber Group Dashboard running at http://{host}:{port}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.shutdown_cleanly()


if __name__ == "__main__":
    p = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    h = sys.argv[2] if len(sys.argv) > 2 else "127.0.0.1"
    run_server(host=h, port=p)
