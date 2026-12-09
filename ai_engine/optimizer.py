"""AI Energy Management System and Predictive Maintenance Monitor."""

from dataclasses import dataclass, field
from .presets import CommodityPreset, get_preset
from .thermal_model import ChamberState, SolarProfile, ThermalSimulator


@dataclass(frozen=True)
class ControlDecision:
    """Actuator commands and mode produced by the AI Energy Management Unit."""

    compressor_duty_pct: int
    fan_duty_pct: int
    mode: str
    reason: str


@dataclass(frozen=True)
class MaintenanceAlert:
    """Predictive maintenance diagnostic alert."""

    code: str
    severity: str
    message: str


class SolarChillOptimizer:
    """
    AI-driven cooling & PCM scheduler for battery-free solar cold storage.

    Predicts upcoming solar decline, prioritizes sub-cooling the PCM thermal bank
    during peak irradiance, and transitions cleanly to low-power PCM thermal hold
    overnight while enforcing compressor anti-short-cycling protection.
    """

    def __init__(self, preset_key: str = "fruits_veg") -> None:
        self.preset: CommodityPreset = get_preset(preset_key)
        self._last_comp_off_hour: float = -10.0
        self._comp_was_on: bool = False

    def decide(
        self,
        hour: float,
        chamber_temp_c: float,
        pcm_soc_pct: float,
        solar_power_w: float,
        door_open: bool = False,
    ) -> ControlDecision:
        """Compute optimal DC compressor & cooling fan duty cycles."""
        h = hour % 24.0
        min_off_hours = 0.05  # 3 minutes anti-short-cycling window
        elapsed_off = (h - self._last_comp_off_hour) if h >= self._last_comp_off_hour else (24.0 - self._last_comp_off_hour + h)
        can_restart = self._comp_was_on or (elapsed_off >= min_off_hours)

        # Solar forecast heuristic: afternoon hours (13:00-17:30) prioritize topping off PCM before dusk.
        approaching_sunset = 13.0 <= h <= 17.5
        reserve_target = min(100.0, self.preset.pcm_reserve_target_pct + (12.0 if approaching_sunset else 0.0))

        comp_duty = 0
        fan_duty = 20
        mode = "STANDBY_SAFE"
        reason = "Chamber within optimal band and PCM reserve sufficient."

        if solar_power_w >= 135.0 and (pcm_soc_pct < reserve_target or chamber_temp_c > self.preset.target_max_c):
            mode = "SOLAR_PCM_CHARGE"
            if can_restart:
                temp_error = max(0.0, chamber_temp_c - self.preset.target_min_c)
                pcm_gap = max(0.0, reserve_target - pcm_soc_pct)
                # Proportional duty avoids wasteful 100% spikes once chamber & PCM approach target.
                comp_duty = int(min(94, max(45, 45 + temp_error * 7.5 + pcm_gap * 0.45)))
                fan_duty = 72 if not door_open else 30
                reason = "Surplus solar PV detected; charging battery-free PCM thermal reserve."
        elif solar_power_w >= 45.0 and chamber_temp_c > self.preset.target_min_c + 0.5:
            mode = "SOLAR_DIRECT_COOL"
            if can_restart:
                temp_error = chamber_temp_c - self.preset.target_min_c
                comp_duty = int(min(88, max(38, 38 + temp_error * 12.0)))
                fan_duty = 60 if not door_open else 25
                reason = "Moderate solar PV; matching compressor load to chamber cooling demand."
        elif chamber_temp_c > self.preset.target_max_c - 0.5:
            mode = "PCM_THERMAL_HOLD"
            comp_duty = 0
            fan_duty = 80 if pcm_soc_pct > 10.0 else 30
            reason = "Low/zero solar; circulating chilled air across PCM bank without battery."
        else:
            mode = "STANDBY_SAFE"
            comp_duty = 0
            fan_duty = 15
            reason = "Chamber in target range; conserving PCM thermal energy."

        if self._comp_was_on and comp_duty == 0:
            self._last_comp_off_hour = h
        self._comp_was_on = comp_duty > 0

        return ControlDecision(
            compressor_duty_pct=comp_duty,
            fan_duty_pct=fan_duty,
            mode=mode,
            reason=reason,
        )


class PredictiveMaintenanceMonitor:
    """Detects sensor drift, compressor degradation, overcurrent, and thermal leaks."""

    def analyze(
        self,
        ds18b20_temp_c: float,
        dht22_temp_c: float,
        solar_current_a: float,
        chamber_temp_c: float,
        prev_chamber_temp_c: float | None,
        compressor_power_w: float,
        pcm_soc_pct: float,
        door_open: bool,
    ) -> list[MaintenanceAlert]:
        alerts: list[MaintenanceAlert] = []

        if abs(ds18b20_temp_c - dht22_temp_c) > 2.5:
            alerts.append(
                MaintenanceAlert(
                    code="SENSOR_DRIFT",
                    severity="warning",
                    message=f"DS18B20 ({ds18b20_temp_c:.1f}C) and DHT22 ({dht22_temp_c:.1f}C) diverged by > 2.5C.",
                )
            )

        if solar_current_a > 12.0:
            alerts.append(
                MaintenanceAlert(
                    code="OVERCURRENT",
                    severity="critical",
                    message=f"Solar/compressor DC current {solar_current_a:.1f}A exceeded 12.0A safety threshold.",
                )
            )

        if (
            prev_chamber_temp_c is not None
            and compressor_power_w >= 110.0
            and not door_open
            and (chamber_temp_c - prev_chamber_temp_c) > 0.4
        ):
            alerts.append(
                MaintenanceAlert(
                    code="COOLING_DEGRADATION",
                    severity="warning",
                    message="Chamber warmed despite high compressor load; inspect condenser airflow or refrigerant.",
                )
            )

        if door_open and chamber_temp_c > 7.5:
            alerts.append(
                MaintenanceAlert(
                    code="DOOR_OPEN_WARM",
                    severity="warning",
                    message="Cold storage door left open while chamber temperature is rising.",
                )
            )

        if pcm_soc_pct < 12.0:
            alerts.append(
                MaintenanceAlert(
                    code="LOW_PCM_RESERVE",
                    severity="info",
                    message="PCM thermal reserve below 12%; reduce door openings until solar peak resumes.",
                )
            )

        return alerts


@dataclass
class SimulationRecord:
    """Single step output combining thermal state, AI decision, and maintenance status."""

    state: ChamberState
    decision: ControlDecision
    alerts: list[MaintenanceAlert] = field(default_factory=list)


def run_simulation(
    preset_key: str = "fruits_veg",
    hours: int = 24,
    dt_hours: float = 0.25,
    start_hour: float = 6.0,
    ambient_max_c: float = 38.0,
    peak_solar_w: float = 320.0,
    initial_chamber_temp_c: float = 14.0,
    initial_pcm_soc_pct: float = 40.0,
    use_ai: bool = True,
    cloud_dip_hour: float | None = 13.5,
) -> list[SimulationRecord]:
    """Run a battery-free solar cold storage simulation using AI or a naive fixed-cycle controller."""
    preset = get_preset(preset_key)
    solar = SolarProfile(
        peak_solar_w=peak_solar_w,
        ambient_max_c=ambient_max_c,
        cloud_dip_hour=cloud_dip_hour,
    )
    sim = ThermalSimulator(
        initial_chamber_temp_c=initial_chamber_temp_c,
        initial_pcm_soc_pct=initial_pcm_soc_pct,
    )
    optimizer = SolarChillOptimizer(preset_key=preset_key)
    monitor = PredictiveMaintenanceMonitor()

    records: list[SimulationRecord] = []
    steps = int(hours / dt_hours)
    prev_temp: float | None = None

    for idx in range(steps):
        hour = (start_hour + idx * dt_hours) % 24.0
        solar_w = solar.solar_power_w(hour)

        if use_ai:
            decision = optimizer.decide(
                hour=hour,
                chamber_temp_c=sim.chamber_temp_c,
                pcm_soc_pct=sim.pcm_soc_pct,
                solar_power_w=solar_w,
            )
        else:
            # Fixed-cycle baseline: runs compressor at fixed 100% duty whenever sufficient sunlight
            # is present and chamber is above deep-chill cutoff, with constant 50% fan overnight.
            if solar_w >= 60.0 and sim.chamber_temp_c > (preset.target_min_c - 1.5):
                decision = ControlDecision(100, 80, "FIXED_ON", "Fixed-cycle full compressor run.")
            else:
                decision = ControlDecision(0, 45, "FIXED_OFF", "Fixed-cycle off.")

        state = sim.step(
            hour=hour,
            dt_hours=dt_hours,
            solar=solar,
            compressor_duty_pct=decision.compressor_duty_pct,
            fan_duty_pct=decision.fan_duty_pct,
            respiration_heat_w=preset.respiration_heat_w,
        )
        alerts = monitor.analyze(
            ds18b20_temp_c=state.chamber_temp_c,
            dht22_temp_c=state.chamber_temp_c + 0.15,
            solar_current_a=state.solar_current_a,
            chamber_temp_c=state.chamber_temp_c,
            prev_chamber_temp_c=prev_temp,
            compressor_power_w=state.compressor_power_w,
            pcm_soc_pct=state.pcm_soc_pct,
            door_open=state.door_open,
        )
        prev_temp = state.chamber_temp_c
        records.append(SimulationRecord(state=state, decision=decision, alerts=alerts))

    return records


def compare_ai_vs_fixed(preset_key: str = "fruits_veg", ambient_max_c: float = 38.0) -> dict[str, dict[str, float]]:
    """Compare 24h AI-optimized PCM dispatch against a fixed-cycle baseline."""
    ai_records = run_simulation(preset_key=preset_key, ambient_max_c=ambient_max_c, use_ai=True)
    fixed_records = run_simulation(preset_key=preset_key, ambient_max_c=ambient_max_c, use_ai=False)
    preset = get_preset(preset_key)

    def summarize(recs: list[SimulationRecord]) -> dict[str, float]:
        dt = 0.25
        energy_wh = sum((r.state.compressor_power_w + r.state.fan_power_w) * dt for r in recs)
        in_band = sum(1 for r in recs if r.state.chamber_temp_c <= preset.target_max_c + 1.0)
        peak_pcm = max(r.state.pcm_soc_pct for r in recs)
        end_temp = recs[-1].state.chamber_temp_c
        avg_temp = sum(r.state.chamber_temp_c for r in recs) / len(recs)
        return {
            "total_energy_wh": round(energy_wh, 2),
            "in_band_pct": round((in_band / len(recs)) * 100.0, 1),
            "peak_pcm_soc_pct": round(peak_pcm, 1),
            "avg_chamber_temp_c": round(avg_temp, 2),
            "end_chamber_temp_c": round(end_temp, 2),
        }

    return {"ai_optimized": summarize(ai_records), "fixed_cycle": summarize(fixed_records)}
