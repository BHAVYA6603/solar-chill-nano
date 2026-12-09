"""Lightweight IoT telemetry server, SQLite store, and community booking API."""

import argparse
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sqlite3
import threading
from urllib.parse import parse_qs, urlparse

from ai_engine.optimizer import PredictiveMaintenanceMonitor, compare_ai_vs_fixed, run_simulation
from ai_engine.presets import COMMODITY_PRESETS, get_preset

STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_DB_PATH = Path(__file__).resolve().parent / "data" / "solar_chill.db"


class TelemetryStore:
    """Thread-safe SQLite persistence for telemetry, presets, and FPO/SHG bookings."""

    def __init__(self, db_path: Path | str = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self._conn.cursor()
            cur.executescript(
                """
                CREATE TABLE IF NOT EXISTS telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    recorded_at TEXT NOT NULL,
                    device_id TEXT NOT NULL,
                    sim_hour REAL,
                    chamber_temp_c REAL NOT NULL,
                    pcm_temp_c REAL NOT NULL,
                    pcm_soc_pct REAL NOT NULL,
                    humidity_pct REAL NOT NULL,
                    solar_voltage_v REAL NOT NULL,
                    solar_current_a REAL NOT NULL,
                    solar_power_w REAL NOT NULL,
                    compressor_duty_pct INTEGER NOT NULL,
                    fan_duty_pct INTEGER NOT NULL,
                    door_open INTEGER NOT NULL DEFAULT 0,
                    mode TEXT NOT NULL,
                    alert_code TEXT NOT NULL DEFAULT 'OK'
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS bookings (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    beneficiary_name TEXT NOT NULL,
                    role_group TEXT NOT NULL,
                    commodity TEXT NOT NULL,
                    crates INTEGER NOT NULL,
                    fee_inr REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'ACTIVE'
                );
                """
            )
            cur.execute(
                "INSERT OR IGNORE INTO settings (key, value) VALUES ('active_preset', 'fruits_veg')"
            )
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    def get_active_preset(self) -> str:
        with self._lock:
            row = self._conn.execute(
                "SELECT value FROM settings WHERE key = 'active_preset'"
            ).fetchone()
            return row["value"] if row else "fruits_veg"

    def set_active_preset(self, preset_key: str) -> str:
        preset = get_preset(preset_key)
        with self._lock:
            self._conn.execute(
                "INSERT OR REPLACE INTO settings (key, value) VALUES ('active_preset', ?)",
                (preset.key,),
            )
            self._conn.commit()
        return preset.key

    def insert_telemetry(self, payload: dict) -> int:
        recorded_at = payload.get("recorded_at") or datetime.now(timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO telemetry (
                    recorded_at, device_id, sim_hour, chamber_temp_c, pcm_temp_c,
                    pcm_soc_pct, humidity_pct, solar_voltage_v, solar_current_a,
                    solar_power_w, compressor_duty_pct, fan_duty_pct, door_open,
                    mode, alert_code
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recorded_at,
                    str(payload.get("device_id", "SCN-UNIT-01")),
                    payload.get("sim_hour"),
                    float(payload["chamber_temp_c"]),
                    float(payload.get("pcm_temp_c", float(payload["chamber_temp_c"]) - 1.5)),
                    float(payload.get("pcm_soc_pct", 50.0)),
                    float(payload["humidity_pct"]),
                    float(payload.get("solar_voltage_v", 0.0)),
                    float(payload.get("solar_current_a", 0.0)),
                    float(payload["solar_power_w"]),
                    int(payload.get("compressor_duty_pct", 0)),
                    int(payload.get("fan_duty_pct", 25)),
                    1 if payload.get("door_open") else 0,
                    str(payload.get("mode", "STANDBY_SAFE")),
                    str(payload.get("alert_code", "OK")),
                ),
            )
            self._conn.commit()
            return int(cur.lastrowid)

    def clear_telemetry(self) -> None:
        with self._lock:
            self._conn.execute("DELETE FROM telemetry")
            self._conn.commit()

    def latest_telemetry(self) -> dict | None:
        with self._lock:
            row = self._conn.execute(
                "SELECT * FROM telemetry ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return dict(row) if row else None

    def telemetry_history(self, limit: int = 96) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM telemetry ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
            return [dict(r) for r in reversed(rows)]

    def add_booking(
        self,
        beneficiary_name: str,
        role_group: str,
        commodity: str,
        crates: int,
        fee_inr: float,
    ) -> dict:
        created_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            cur = self._conn.execute(
                """
                INSERT INTO bookings (created_at, beneficiary_name, role_group, commodity, crates, fee_inr, status)
                VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE')
                """,
                (created_at, beneficiary_name, role_group, commodity, int(crates), float(fee_inr)),
            )
            self._conn.commit()
            row = self._conn.execute("SELECT * FROM bookings WHERE id = ?", (cur.lastrowid,)).fetchone()
            return dict(row)

    def list_bookings(self) -> list[dict]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM bookings ORDER BY id DESC LIMIT 25"
            ).fetchall()
            return [dict(r) for r in rows]

    def seed_if_empty(self) -> None:
        if self.latest_telemetry() is not None:
            return
        records = run_simulation(preset_key=self.get_active_preset(), hours=24)
        for rec in records:
            alert_code = rec.alerts[0].code if rec.alerts else "OK"
            self.insert_telemetry(
                {
                    "device_id": "SCN-SIM-01",
                    "sim_hour": rec.state.hour,
                    "chamber_temp_c": rec.state.chamber_temp_c,
                    "pcm_temp_c": rec.state.pcm_temp_c,
                    "pcm_soc_pct": rec.state.pcm_soc_pct,
                    "humidity_pct": rec.state.humidity_pct,
                    "solar_voltage_v": rec.state.solar_voltage_v,
                    "solar_current_a": rec.state.solar_current_a,
                    "solar_power_w": rec.state.solar_power_w,
                    "compressor_duty_pct": rec.decision.compressor_duty_pct,
                    "fan_duty_pct": rec.decision.fan_duty_pct,
                    "door_open": rec.state.door_open,
                    "mode": rec.decision.mode,
                    "alert_code": alert_code,
                }
            )
        if not self.list_bookings():
            self.add_booking("Lakshmi SHG", "Women SHG", "Tomatoes & Okra", 6, 90.0)
            self.add_booking("Guntur Dairy Co-op", "Dairy Center", "Raw Milk Cans", 4, 80.0)


def make_handler(store: TelemetryStore):
    """Build an HTTP handler class bound to the provided TelemetryStore."""
    monitor = PredictiveMaintenanceMonitor()

    class SolarChillHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # noqa: A002
            return

        def _send_json(self, data: dict | list, status: int = HTTPStatus.OK) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b"{}"
            return json.loads(raw.decode("utf-8"))

        def _serve_static(self, filename: str, content_type: str) -> None:
            path = STATIC_DIR / filename
            if not path.is_file():
                self.send_error(HTTPStatus.NOT_FOUND)
                return
            data = path.read_bytes()
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            if parsed.path in ("/", "/index.html"):
                self._serve_static("index.html", "text/html; charset=utf-8")
                return
            if parsed.path == "/styles.css":
                self._serve_static("styles.css", "text/css; charset=utf-8")
                return
            if parsed.path == "/app.js":
                self._serve_static("app.js", "application/javascript; charset=utf-8")
                return
            if parsed.path == "/api/status":
                preset_key = store.get_active_preset()
                preset = get_preset(preset_key)
                latest = store.latest_telemetry()
                bookings = store.list_bookings()
                self._send_json(
                    {
                        "latest": latest,
                        "preset": {
                            "key": preset.key,
                            "name": preset.name,
                            "target_min_c": preset.target_min_c,
                            "target_max_c": preset.target_max_c,
                            "humidity_min_pct": preset.humidity_min_pct,
                            "humidity_max_pct": preset.humidity_max_pct,
                        },
                        "available_presets": {
                            k: v.name for k, v in COMMODITY_PRESETS.items()
                        },
                        "bookings_count": len(bookings),
                        "total_crates": sum(b["crates"] for b in bookings),
                    }
                )
                return
            if parsed.path == "/api/history":
                qs = parse_qs(parsed.query)
                limit = int(qs.get("limit", ["96"])[0])
                self._send_json({"records": store.telemetry_history(limit=limit)})
                return
            if parsed.path == "/api/bookings":
                self._send_json({"bookings": store.list_bookings()})
                return
            self.send_error(HTTPStatus.NOT_FOUND)

        def do_POST(self) -> None:  # noqa: N802
            parsed = urlparse(self.path)
            try:
                body = self._read_json()
            except json.JSONDecodeError:
                self._send_json({"error": "Invalid JSON"}, HTTPStatus.BAD_REQUEST)
                return

            if parsed.path == "/api/telemetry":
                required = ("chamber_temp_c", "humidity_pct", "solar_power_w")
                if any(k not in body for k in required):
                    self._send_json(
                        {"error": "Missing required telemetry fields"},
                        HTTPStatus.BAD_REQUEST,
                    )
                    return
                if "alert_code" not in body:
                    prev = store.latest_telemetry()
                    alerts = monitor.analyze(
                        ds18b20_temp_c=float(body["chamber_temp_c"]),
                        dht22_temp_c=float(body.get("backup_temp_c", body["chamber_temp_c"])),
                        solar_current_a=float(body.get("solar_current_a", 0.0)),
                        chamber_temp_c=float(body["chamber_temp_c"]),
                        prev_chamber_temp_c=prev["chamber_temp_c"] if prev else None,
                        compressor_power_w=float(body.get("compressor_duty_pct", 0)) * 1.75,
                        pcm_soc_pct=float(body.get("pcm_soc_pct", 50.0)),
                        door_open=bool(body.get("door_open", False)),
                    )
                    body["alert_code"] = alerts[0].code if alerts else "OK"
                row_id = store.insert_telemetry(body)
                self._send_json({"id": row_id, "status": "ok"}, HTTPStatus.CREATED)
                return

            if parsed.path == "/api/preset":
                key = str(body.get("preset", "fruits_veg"))
                if key not in COMMODITY_PRESETS:
                    self._send_json({"error": "Unknown preset"}, HTTPStatus.BAD_REQUEST)
                    return
                saved = store.set_active_preset(key)
                self._send_json({"active_preset": saved})
                return

            if parsed.path == "/api/simulate":
                preset_key = str(body.get("preset", store.get_active_preset()))
                ambient_peak = float(body.get("ambient_peak_c", 38.0))
                store.set_active_preset(preset_key)
                store.clear_telemetry()
                records = run_simulation(
                    preset_key=preset_key,
                    ambient_max_c=ambient_peak,
                    hours=24,
                )
                for rec in records:
                    store.insert_telemetry(
                        {
                            "device_id": "SCN-SIM-01",
                            "sim_hour": rec.state.hour,
                            "chamber_temp_c": rec.state.chamber_temp_c,
                            "pcm_temp_c": rec.state.pcm_temp_c,
                            "pcm_soc_pct": rec.state.pcm_soc_pct,
                            "humidity_pct": rec.state.humidity_pct,
                            "solar_voltage_v": rec.state.solar_voltage_v,
                            "solar_current_a": rec.state.solar_current_a,
                            "solar_power_w": rec.state.solar_power_w,
                            "compressor_duty_pct": rec.decision.compressor_duty_pct,
                            "fan_duty_pct": rec.decision.fan_duty_pct,
                            "door_open": rec.state.door_open,
                            "mode": rec.decision.mode,
                            "alert_code": rec.alerts[0].code if rec.alerts else "OK",
                        }
                    )
                comparison = compare_ai_vs_fixed(preset_key=preset_key, ambient_max_c=ambient_peak)
                self._send_json({"preset": preset_key, "comparison": comparison, "steps": len(records)})
                return

            if parsed.path == "/api/bookings":
                name = str(body.get("beneficiary_name", "")).strip()
                role_group = str(body.get("role_group", "Farmer")).strip()
                commodity = str(body.get("commodity", "Vegetables")).strip()
                crates = int(body.get("crates", 1))
                fee_inr = float(body.get("fee_inr", crates * 15.0))
                if not name or crates <= 0:
                    self._send_json({"error": "Invalid booking input"}, HTTPStatus.BAD_REQUEST)
                    return
                created = store.add_booking(name, role_group, commodity, crates, fee_inr)
                self._send_json({"booking": created}, HTTPStatus.CREATED)
                return

            self.send_error(HTTPStatus.NOT_FOUND)

    return SolarChillHandler


def create_server(
    host: str = "127.0.0.1",
    port: int = 8080,
    db_path: Path | str = DEFAULT_DB_PATH,
    seed: bool = True,
) -> tuple[ThreadingHTTPServer, TelemetryStore]:
    """Create and configure the HTTP server and SQLite telemetry store."""
    store = TelemetryStore(db_path=db_path)
    if seed:
        store.seed_if_empty()
    server = ThreadingHTTPServer((host, port), make_handler(store))
    return server, store


def main() -> None:
    parser = argparse.ArgumentParser(description="Solar Chill Nano IoT Monitoring Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host")
    parser.add_argument("--port", type=int, default=8080, help="Bind port")
    parser.add_argument("--db", default=str(DEFAULT_DB_PATH), help="SQLite database path")
    args = parser.parse_args()

    server, store = create_server(host=args.host, port=args.port, db_path=args.db, seed=True)
    print(f"Solar Chill Nano Dashboard running at http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        store.close()


if __name__ == "__main__":
    main()
