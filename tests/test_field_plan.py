"""Automated verification suite aligned with the Solar Chill Nano Field Testing Plan."""

import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from ai_engine.optimizer import (
    PredictiveMaintenanceMonitor,
    SolarChillOptimizer,
    compare_ai_vs_fixed,
    run_simulation,
)
from ai_engine.thermal_model import SolarProfile, ThermalSimulator
from dashboard.server import create_server


class FieldTestingPlanSuite(unittest.TestCase):
    """Implements TC-01 through TC-06 from docs/FIELD_TESTING_PLAN.md."""

    def test_tc01_temperature_and_humidity_monitoring(self) -> None:
        """TC-01: Verify chamber temp/humidity tracking and DS18B20/DHT22 drift detection."""
        sim = ThermalSimulator(initial_chamber_temp_c=10.0, initial_pcm_soc_pct=60.0)
        solar = SolarProfile(peak_solar_w=300.0)
        state = sim.step(hour=12.0, dt_hours=0.25, solar=solar, compressor_duty_pct=80, fan_duty_pct=70)

        self.assertGreaterEqual(state.humidity_pct, 65.0)
        self.assertLessEqual(state.humidity_pct, 96.0)
        self.assertLess(state.chamber_temp_c, 10.0)

        monitor = PredictiveMaintenanceMonitor()
        alerts_ok = monitor.analyze(
            ds18b20_temp_c=4.5,
            dht22_temp_c=4.8,
            solar_current_a=5.2,
            chamber_temp_c=4.5,
            prev_chamber_temp_c=4.7,
            compressor_power_w=120.0,
            pcm_soc_pct=70.0,
            door_open=False,
        )
        self.assertEqual(alerts_ok, [])

        alerts_drift = monitor.analyze(
            ds18b20_temp_c=4.2,
            dht22_temp_c=7.8,
            solar_current_a=5.2,
            chamber_temp_c=4.2,
            prev_chamber_temp_c=4.3,
            compressor_power_w=120.0,
            pcm_soc_pct=70.0,
            door_open=False,
        )
        self.assertTrue(any(a.code == "SENSOR_DRIFT" for a in alerts_drift))

    def test_tc02_solar_pv_output(self) -> None:
        """TC-02: Verify MPPT solar output curve (zero at night, peak at midday, cloud dip)."""
        solar = SolarProfile(peak_solar_w=320.0, cloud_dip_hour=14.0, cloud_factor=0.5)
        self.assertEqual(solar.solar_power_w(2.0), 0.0)
        self.assertEqual(solar.solar_voltage_current(2.0), (0.0, 0.0))

        noon_w = solar.solar_power_w(12.25)
        noon_v, noon_a = solar.solar_voltage_current(12.25)
        self.assertGreater(noon_w, 280.0)
        self.assertGreater(noon_v, 24.0)
        self.assertAlmostEqual(noon_v * noon_a, noon_w, delta=2.0)

        dip_w = solar.solar_power_w(14.0)
        self.assertLess(dip_w, noon_w * 0.7)

    def test_tc03_cooling_performance(self) -> None:
        """TC-03: Verify chamber pull-down and battery-free overnight PCM thermal hold."""
        records = run_simulation(preset_key="fruits_veg", hours=24, initial_chamber_temp_c=16.0)
        self.assertEqual(len(records), 96)

        day_temps = [r.state.chamber_temp_c for r in records if 10.0 <= r.state.hour <= 18.0]
        night_temps = [r.state.chamber_temp_c for r in records if r.state.hour >= 22.0 or r.state.hour <= 5.5]
        peak_pcm_soc = max(r.state.pcm_soc_pct for r in records)

        self.assertLess(min(day_temps), 6.5)
        self.assertGreater(peak_pcm_soc, 80.0)
        self.assertLess(max(night_temps), 9.0)

    def test_tc04_ai_optimization(self) -> None:
        """TC-04: Verify AI + PCM scheduler saves electrical energy vs fixed-cycle cooling."""
        comparison = compare_ai_vs_fixed(preset_key="fruits_veg", ambient_max_c=38.0)
        ai = comparison["ai_optimized"]
        fixed = comparison["fixed_cycle"]

        self.assertLess(ai["total_energy_wh"], fixed["total_energy_wh"])
        self.assertGreaterEqual(ai["in_band_pct"], 85.0)
        self.assertGreaterEqual(ai["peak_pcm_soc_pct"], 85.0)

    def test_tc05_iot_communication(self) -> None:
        """TC-05: Verify HTTP telemetry ingestion, SQLite persistence, and dashboard APIs."""
        with tempfile.TemporaryDirectory() as tmpdir:
            db_file = Path(tmpdir) / "test_telemetry.db"
            server, store = create_server(host="127.0.0.1", port=0, db_path=db_file, seed=False)
            port = server.server_address[1]
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{port}"
                telemetry_req = Request(
                    f"{base}/api/telemetry",
                    data=json.dumps(
                        {
                            "device_id": "SCN-TEST-01",
                            "chamber_temp_c": 4.4,
                            "pcm_temp_c": -1.2,
                            "pcm_soc_pct": 88.0,
                            "humidity_pct": 86.5,
                            "solar_voltage_v": 27.2,
                            "solar_current_a": 8.4,
                            "solar_power_w": 228.5,
                            "compressor_duty_pct": 75,
                            "fan_duty_pct": 70,
                            "mode": "SOLAR_PCM_CHARGE",
                        }
                    ).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(telemetry_req) as resp:
                    self.assertEqual(resp.status, 201)

                with urlopen(f"{base}/api/status") as resp:
                    status = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(status["latest"]["device_id"], "SCN-TEST-01")
                self.assertEqual(status["latest"]["mode"], "SOLAR_PCM_CHARGE")

                sim_req = Request(
                    f"{base}/api/simulate",
                    data=json.dumps({"preset": "dairy", "ambient_peak_c": 37.0}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urlopen(sim_req) as resp:
                    sim_data = json.loads(resp.read().decode("utf-8"))
                self.assertEqual(sim_data["steps"], 96)
                self.assertEqual(sim_data["preset"], "dairy")
            finally:
                server.shutdown()
                server.server_close()
                store.close()

    def test_tc06_reliability_and_power(self) -> None:
        """TC-06: Verify zero-solar battery-free safety, anti-short-cycling, and fault alerts."""
        opt = SolarChillOptimizer(preset_key="fisheries")
        # Run during solar, turn off, then attempt immediate restart inside anti-short-cycle window.
        on_decision = opt.decide(hour=12.0, chamber_temp_c=6.0, pcm_soc_pct=50.0, solar_power_w=200.0)
        self.assertGreater(on_decision.compressor_duty_pct, 0)

        off_decision = opt.decide(hour=12.01, chamber_temp_c=1.0, pcm_soc_pct=96.0, solar_power_w=200.0)
        self.assertEqual(off_decision.compressor_duty_pct, 0)

        blocked_restart = opt.decide(hour=12.02, chamber_temp_c=6.0, pcm_soc_pct=50.0, solar_power_w=200.0)
        self.assertEqual(blocked_restart.compressor_duty_pct, 0)

        # Overnight zero-solar: compressor stays off, fan drives PCM hold.
        night_decision = opt.decide(hour=23.0, chamber_temp_c=4.0, pcm_soc_pct=65.0, solar_power_w=0.0)
        self.assertEqual(night_decision.compressor_duty_pct, 0)
        self.assertEqual(night_decision.mode, "PCM_THERMAL_HOLD")
        self.assertGreater(night_decision.fan_duty_pct, 50)

        monitor = PredictiveMaintenanceMonitor()
        faults = monitor.analyze(
            ds18b20_temp_c=8.2,
            dht22_temp_c=8.1,
            solar_current_a=13.4,
            chamber_temp_c=8.2,
            prev_chamber_temp_c=7.5,
            compressor_power_w=135.0,
            pcm_soc_pct=8.0,
            door_open=False,
        )
        codes = {f.code for f in faults}
        self.assertIn("OVERCURRENT", codes)
        self.assertIn("COOLING_DEGRADATION", codes)
        self.assertIn("LOW_PCM_RESERVE", codes)


if __name__ == "__main__":
    unittest.main()
