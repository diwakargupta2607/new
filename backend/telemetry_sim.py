"""Background IoT Telemetry Simulation Engine & SSE Pub-Sub Broker.

Generates realistic simulated HVAC JSON payloads (DEMO DATA) matching Section 5
for live streaming to dashboard subscribers without claiming live physical ACs.
"""
import json
import queue
import random
import threading
import time
from datetime import datetime, timezone

from .db import get_conn


class TelemetryBroker:
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._subscribers: list[queue.Queue] = []
        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._rng = random.Random(42)

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=64)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def publish(self, event_name: str, payload: dict) -> None:
        msg = f"event: {event_name}\ndata: {json.dumps(payload)}\n\n"
        with self._lock:
            dead = []
            for q in self._subscribers:
                try:
                    q.put_nowait(msg)
                except queue.Full:
                    dead.append(q)
            for d in dead:
                self._subscribers.remove(d)

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=2.0)

    def _run_loop(self) -> None:
        conn = get_conn(self.db_path)
        tick = 0
        try:
            while not self._stop_event.is_set():
                time.sleep(3.0)
                if self._stop_event.is_set():
                    break
                tick += 1
                now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
                # Rotate updates across the top 15 online showcase devices every tick
                rows = conn.execute(
                    """SELECT * FROM devices
                       WHERE cloud_status='connected'
                       ORDER BY CASE WHEN device_id='AMBER_AC_001' THEN 0 ELSE 1 END, device_id
                       LIMIT 15"""
                ).fetchall()
                updates = []
                for row in rows:
                    set_t = float(row["set_temperature"])
                    prev_room = float(row["room_temperature"])
                    # Realistic thermal inertia toward set temp when compressor is ON
                    if row["power_state"] == "ON":
                        if row["compressor_status"] == "ON":
                            delta = self._rng.uniform(-0.25, 0.10)
                            if prev_room <= set_t - 0.5:
                                comp = "OFF"
                            else:
                                comp = "ON"
                        else:
                            delta = self._rng.uniform(-0.05, 0.25)
                            comp = "ON" if prev_room >= set_t + 0.8 else "OFF"
                        room_t = round(max(17.0, min(38.0, prev_room + delta)), 1)
                        volt = round(max(205.0, min(245.0, float(row["voltage"]) + self._rng.uniform(-1.5, 1.5))), 1)
                        if comp == "ON":
                            base_a = 4.2 if row["capacity"] == "1 Ton" else (5.2 if row["capacity"] == "1.5 Ton" else 7.2)
                            curr = round(max(2.5, base_a + 0.15 * (room_t - set_t) + self._rng.uniform(-0.2, 0.2)), 2)
                            pwr = round(volt * curr * 0.94, 0)
                        else:
                            curr = round(0.24 + self._rng.uniform(-0.03, 0.03), 2)
                            pwr = round(volt * curr * 0.9, 0)
                        energy = round(float(row["energy_kwh"]) + (pwr / 1000.0) * (3.0 / 3600.0), 3)
                    else:
                        room_t = prev_room
                        comp = "OFF"
                        volt = float(row["voltage"])
                        curr = 0.0
                        pwr = 0.0
                        energy = float(row["energy_kwh"])

                    rssi = max(-85, min(-40, int(row["rssi"]) + self._rng.randint(-2, 2)))
                    uptime = int(row["uptime_sec"]) + 3
                    op_dur = int(row["operating_duration_min"]) + (1 if tick % 20 == 0 and row["power_state"] == "ON" else 0)

                    conn.execute(
                        """UPDATE devices
                           SET room_temperature=?, compressor_status=?, voltage=?, current_amp=?,
                               power_watt=?, energy_kwh=?, rssi=?, last_communication=?,
                               uptime_sec=?, operating_duration_min=?
                           WHERE device_id=?""",
                        (room_t, comp, volt, curr, pwr, energy, rssi, now, uptime, op_dur, row["device_id"]),
                    )

                    # Store periodic point in telemetry_history every 4 ticks (~12s) for smooth live graphs
                    if tick % 4 == 0 or row["device_id"] == "AMBER_AC_001":
                        conn.execute(
                            """INSERT INTO telemetry_history (
                                device_id, ts, power, mode, set_temperature, room_temperature,
                                fan_speed, compressor_status, voltage, current_amp, power_watt,
                                energy_kwh, wifi_status, rssi, cloud_status, is_simulated
                            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                            (
                                row["device_id"], now, row["power_state"], row["mode"], set_t, room_t,
                                row["fan_speed"], comp, volt, curr, pwr, energy,
                                row["wifi_status"], rssi, row["cloud_status"],
                            ),
                        )

                    # Build Section 5 compliant JSON packet for SSE stream
                    updates.append({
                        "demo_data": True,
                        "device_id": row["device_id"],
                        "serial_number": row["serial_number"],
                        "model": row["model"],
                        "timestamp": now,
                        "connectivity": {
                            "wifi_status": row["wifi_status"],
                            "rssi": rssi,
                            "cloud_status": row["cloud_status"],
                        },
                        "ac_status": {
                            "power": row["power_state"],
                            "mode": row["mode"],
                            "set_temperature": set_t,
                            "room_temperature": room_t,
                            "fan_speed": row["fan_speed"],
                            "compressor_status": comp,
                        },
                        "electrical_parameters": {
                            "voltage": volt,
                            "current": curr,
                            "power": pwr,
                            "energy": energy,
                        },
                    })
                conn.commit()
                self.publish("telemetry_batch", {"demo_data": True, "timestamp": now, "updates": updates})
        finally:
            conn.close()
