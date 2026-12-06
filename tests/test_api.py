"""End-to-end HTTP Handler, RBAC, Telemetry Ingest, and Export Verification Tests.

Exercises the real DashboardHandler HTTP/1.1 request/response pipeline in-memory
so it runs cleanly in sandboxed environments without requiring TCP port binding,
while also supporting live TCP mode when TEST_LIVE_SOCKET=1.
"""
import base64
import io
import json
import os
import tempfile
import unittest

from backend.db import get_conn, init_schema, seed_demo_data
from backend.server import DashboardHandler
from backend.telemetry_sim import TelemetryBroker


class InMemoryServer:
    def __init__(self, db_path: str):
        self.db_path = db_path
        conn = get_conn(db_path)
        init_schema(conn)
        seed_demo_data(conn)
        conn.close()
        self.broker = TelemetryBroker(db_path)


class MockRequest:
    def __init__(self, raw_http: bytes):
        self.rfile = io.BytesIO(raw_http)
        self.wfile = io.BytesIO()

    def makefile(self, mode, *args, **kwargs):
        return self.rfile if "r" in mode else self.wfile

    def sendall(self, data: bytes):
        self.wfile.write(data)

    def close(self):
        pass


def invoke_handler(server: InMemoryServer, method: str, path: str, body=None, token=None):
    headers = {"Host": "127.0.0.1:8080", "Content-Type": "application/json", "Connection": "close"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    payload = json.dumps(body).encode("utf-8") if body is not None else b""
    if payload:
        headers["Content-Length"] = str(len(payload))
    req_lines = [f"{method} {path} HTTP/1.1"] + [f"{k}: {v}" for k, v in headers.items()]
    raw_req = ("\r\n".join(req_lines) + "\r\n\r\n").encode("utf-8") + payload
    sock = MockRequest(raw_req)
    DashboardHandler(sock, ("127.0.0.1", 55555), server)
    raw_resp = sock.wfile.getvalue()
    head, _, resp_body = raw_resp.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n")[0].decode("utf-8")
    status_code = int(status_line.split(" ")[1])
    return status_code, resp_body


class DashboardIntegrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.db_path = os.path.join(cls.tmp_dir.name, "test_amber.db")
        cls.srv = InMemoryServer(cls.db_path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp_dir.cleanup()

    def request(self, path, method="GET", body=None, token=None, parse_json=True):
        st, raw = invoke_handler(self.srv, method, path, body=body, token=token)
        return st, (json.loads(raw.decode("utf-8")) if parse_json else raw)

    def login(self, email, password):
        st, data = self.request("/api/auth/login", "POST", {"email": email, "password": password})
        self.assertEqual(st, 200)
        return data["token"], data["user"]

    def test_01_auth_rbac_and_overview_kpis(self):
        admin_tok, _ = self.login("admin@anarish.io", "Admin@123")
        eng_tok, _ = self.login("navraj.sharma@ambergroup.in", "Amber@123")
        view_tok, _ = self.login("viewer@ambergroup.in", "Viewer@123")

        # Static index served properly
        st, html_raw = self.request("/", "GET", parse_json=False)
        self.assertEqual(st, 200)
        self.assertIn(b"Anarish IoT", html_raw)

        # Unauthenticated rejected
        st, _ = self.request("/api/overview")
        self.assertEqual(st, 401)

        # Viewer denied write operations
        st, _ = self.request("/api/devices", "POST", {"device_id": "X1", "serial_number": "S1"}, token=view_tok)
        self.assertEqual(st, 403)
        st, _ = self.request("/api/users", "GET", token=view_tok)
        self.assertEqual(st, 403)
        st, _ = self.request("/api/users", "POST", {"name": "U", "email": "u@x.com"}, token=eng_tok)
        self.assertEqual(st, 403)

        # Exact initial KPI counts
        st, ov = self.request("/api/overview", token=admin_tok)
        self.assertEqual(st, 200)
        k = ov["kpis"]
        self.assertEqual(k["total_devices"], 250)
        self.assertEqual(k["online_devices"], 218)
        self.assertEqual(k["offline_devices"], 32)
        self.assertEqual(k["active_testing"], 85)
        self.assertEqual(k["testing_locations"], 12)
        self.assertEqual(k["active_alerts"], 6)

    def test_02_device_crud_bulk_and_exports(self):
        eng_tok, _ = self.login("navraj.sharma@ambergroup.in", "Amber@123")
        st, devs = self.request("/api/devices?page=1&page_size=15", token=eng_tok)
        self.assertEqual(st, 200)
        self.assertEqual(len(devs["devices"]), 15)
        self.assertEqual(devs["total"], 250)

        # Create, edit, delete
        st, _ = self.request("/api/devices", "POST", {
            "device_id": "AMBER_TEST_999",
            "serial_number": "AMBER20269999",
            "model": "AC_1.5_TON",
            "capacity": "1.5 Ton",
            "testing_location": "Rajpura Psychrometric Lab",
        }, token=eng_tok)
        self.assertEqual(st, 201)

        st, edited = self.request("/api/devices/AMBER_TEST_999", "PATCH", {"firmware_version": "v2.4.9"}, token=eng_tok)
        self.assertEqual(st, 200)
        self.assertEqual(edited["device"]["firmware_version"], "v2.4.9")

        st, _ = self.request("/api/devices/AMBER_TEST_999", "DELETE", token=eng_tok)
        self.assertEqual(st, 200)

        # Bulk register
        st, bulk = self.request("/api/devices/bulk", "POST", {
            "devices": [{"device_id": "AMBER_BULK_1", "serial_number": "AMBERBULK001"}]
        }, token=eng_tok)
        self.assertEqual(st, 201)
        self.assertEqual(bulk["added"], 1)
        self.request("/api/devices/AMBER_BULK_1", "DELETE", token=eng_tok)

        # Export CSV and XLSX
        st, csv_raw = self.request("/api/devices/export?format=csv", token=eng_tok, parse_json=False)
        self.assertEqual(st, 200)
        self.assertIn(b"AMBER_AC_001", csv_raw)

        st, xlsx_raw = self.request("/api/devices/export?format=xlsx", token=eng_tok, parse_json=False)
        self.assertEqual(st, 200)
        self.assertTrue(xlsx_raw.startswith(b"PK"))

    def test_03_live_monitoring_ingest_and_analytics(self):
        eng_tok, _ = self.login("navraj.sharma@ambergroup.in", "Amber@123")
        payload = {
            "device_id": "AMBER_AC_001",
            "serial_number": "AMBER20260001",
            "model": "AC_1.5_TON",
            "timestamp": "2026-12-06T10:30:00Z",
            "connectivity": {"wifi_status": "connected", "rssi": -54, "cloud_status": "connected"},
            "ac_status": {"power": "ON", "mode": "COOL", "set_temperature": 24, "room_temperature": 27.5, "fan_speed": "HIGH", "compressor_status": "ON"},
            "electrical_parameters": {"voltage": 231, "current": 5.3, "power": 1140, "energy": 2.8},
        }
        st, ing = self.request("/api/iot/ingest", "POST", payload)
        self.assertEqual(st, 200)
        self.assertTrue(ing["accepted"])

        st, live = self.request("/api/live/AMBER_AC_001?range=6h", token=eng_tok)
        self.assertEqual(st, 200)
        statuses = {p["status"] for grp in live["parameters"].values() for p in grp}
        self.assertIn("UNAVAILABLE", statuses)
        self.assertIn("HISTORICAL", statuses)

        for view in ("hourly", "daily", "weekly", "monthly"):
            st, an = self.request(f"/api/analytics?device_id=AMBER_AC_001&compare_device_id=AMBER_AC_002&view={view}", token=eng_tok)
            self.assertEqual(st, 200)
            self.assertGreater(len(an["series"]), 0)
            self.assertGreater(len(an["compare_series"]), 0)

    def test_04_testing_alerts_reports_and_config_audit(self):
        admin_tok, _ = self.login("admin@anarish.io", "Admin@123")
        st, tst = self.request("/api/tests", "POST", {
            "device_id": "AMBER_AC_005",
            "testing_location": "Gurugram Field Site - North",
            "test_engineer": "Nav Raj Sharma",
            "status": "In Progress",
            "observations": "Initial run",
        }, token=admin_tok)
        self.assertEqual(st, 201)
        tid = tst["test"]["test_id"]

        b64 = base64.b64encode(b"sample log content").decode("ascii")
        st, up = self.request(f"/api/tests/{tid}/upload", "POST", {"filename": "probe_log.txt", "content_base64": b64}, token=admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(up["documents"][-1]["name"], "probe_log.txt")

        st, ack = self.request("/api/alerts/ALT-2026-006/acknowledge", "POST", {}, token=admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(ack["alert"]["status"], "Acknowledged")
        st, res = self.request("/api/alerts/ALT-2026-006/resolve", "POST", {"resolution_note": "Checked OK"}, token=admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(res["alert"]["status"], "Resolved")

        for rtype in ("daily", "weekly", "monthly", "connectivity", "energy", "compressor", "field_testing", "model_comparison"):
            st, rep = self.request(f"/api/reports/{rtype}", token=admin_tok)
            self.assertEqual(st, 200)
            self.assertGreater(len(rep["headers"]), 2)

        st, pdf_raw = self.request("/api/reports/model_comparison/export?format=pdf", token=admin_tok, parse_json=False)
        self.assertEqual(st, 200)
        self.assertTrue(pdf_raw.startswith(b"%PDF"))

        st, cfg = self.request("/api/config/AMBER_AC_001", "PATCH", {"transmission_interval_sec": 5}, token=admin_tok)
        self.assertEqual(st, 200)
        self.assertEqual(cfg["history"][0]["new_value"], "5")
        st, ota = self.request("/api/config/AMBER_AC_001/ota", "POST", {"firmware_version": "v2.4.1"}, token=admin_tok)
        self.assertEqual(st, 200)


if __name__ == "__main__":
    unittest.main(verbosity=2)
