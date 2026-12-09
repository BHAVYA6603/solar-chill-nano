"""Physics-inspired thermal & battery-free PCM simulation model for Solar Chill Nano."""

from dataclasses import dataclass
import math


@dataclass
class SolarProfile:
    """Models rural daily solar PV + MPPT output and ambient temperature."""

    peak_solar_w: float = 320.0
    ambient_min_c: float = 24.0
    ambient_max_c: float = 38.0
    cloud_dip_hour: float | None = None
    cloud_factor: float = 0.45

    def ambient_temp_c(self, hour: float) -> float:
        """Diurnal ambient temperature peaking around 14:30 local time."""
        h = hour % 24.0
        mid = 0.5 * (self.ambient_min_c + self.ambient_max_c)
        amp = 0.5 * (self.ambient_max_c - self.ambient_min_c)
        return mid + amp * math.sin(math.pi * (h - 8.5) / 12.0)

    def solar_power_w(self, hour: float) -> float:
        """MPPT DC power output (W); zero overnight (18:30 to 06:00)."""
        h = hour % 24.0
        if h < 6.0 or h > 18.5:
            return 0.0
        irradiance = math.sin(math.pi * (h - 6.0) / 12.5) ** 1.15
        watts = self.peak_solar_w * max(0.0, irradiance)
        if self.cloud_dip_hour is not None and abs(h - self.cloud_dip_hour) <= 0.75:
            watts *= self.cloud_factor
        return round(watts, 2)

    def solar_voltage_current(self, hour: float) -> tuple[float, float]:
        """Return (MPPT DC bus voltage V, solar current A) for telemetry."""
        watts = self.solar_power_w(hour)
        if watts <= 0.5:
            return 0.0, 0.0
        voltage = 24.0 + min(4.0, (watts / self.peak_solar_w) * 4.0)
        current = watts / voltage
        return round(voltage, 2), round(current, 2)


@dataclass
class ChamberState:
    """Instantaneous physical state of the cold storage unit."""

    hour: float
    chamber_temp_c: float
    pcm_soc_pct: float
    pcm_temp_c: float
    humidity_pct: float
    ambient_temp_c: float
    solar_voltage_v: float
    solar_current_a: float
    solar_power_w: float
    compressor_power_w: float
    fan_power_w: float
    door_open: bool = False


class ThermalSimulator:
    """Simulates heat transfer between ambient, chamber, DC refrigeration, and PCM."""

    def __init__(
        self,
        initial_chamber_temp_c: float = 16.0,
        initial_pcm_soc_pct: float = 35.0,
        pcm_capacity_wh: float = 950.0,
        chamber_thermal_mass_wh_per_c: float = 42.0,
        ua_wall_w_per_c: float = 1.85,
        compressor_max_electrical_w: float = 175.0,
        compressor_cop: float = 2.6,
        fan_max_electrical_w: float = 18.0,
    ) -> None:
        self.pcm_capacity_wh = pcm_capacity_wh
        self.chamber_thermal_mass_wh_per_c = chamber_thermal_mass_wh_per_c
        self.ua_wall_w_per_c = ua_wall_w_per_c
        self.compressor_max_electrical_w = compressor_max_electrical_w
        self.compressor_cop = compressor_cop
        self.fan_max_electrical_w = fan_max_electrical_w

        self.chamber_temp_c = initial_chamber_temp_c
        self.pcm_soc_pct = max(0.0, min(100.0, initial_pcm_soc_pct))
        self.humidity_pct = 86.0

    @property
    def pcm_temp_c(self) -> float:
        """Approximate PCM core temperature based on latent state of charge."""
        # At 100% SOC -> -3.5 C; around 50% -> ~0 C phase transition; 0% -> +6 C
        if self.pcm_soc_pct >= 80.0:
            return round(-0.5 - ((self.pcm_soc_pct - 80.0) / 20.0) * 3.0, 2)
        if self.pcm_soc_pct >= 15.0:
            return round(0.5 - ((self.pcm_soc_pct - 15.0) / 65.0) * 1.0, 2)
        return round(6.0 - (self.pcm_soc_pct / 15.0) * 5.5, 2)

    def step(
        self,
        hour: float,
        dt_hours: float,
        solar: SolarProfile,
        compressor_duty_pct: int,
        fan_duty_pct: int,
        respiration_heat_w: float = 18.0,
        door_open: bool = False,
        efficiency_factor: float = 1.0,
    ) -> ChamberState:
        """Advance thermal state by dt_hours under battery-free solar power constraints."""
        ambient_c = solar.ambient_temp_c(hour)
        solar_v, solar_a = solar.solar_voltage_current(hour)
        solar_w = solar.solar_power_w(hour)

        # Battery-free constraint: electrical actuators can only draw available solar power.
        requested_fan_w = (max(0, min(100, fan_duty_pct)) / 100.0) * self.fan_max_electrical_w
        requested_comp_w = (max(0, min(100, compressor_duty_pct)) / 100.0) * self.compressor_max_electrical_w

        # Small 5W ESP32 + sensor overhead; fan runs from residual/MPPT DC bus.
        available_for_actuators = max(0.0, solar_w - 5.0)
        actual_comp_w = min(requested_comp_w, available_for_actuators)
        remaining_w = max(0.0, available_for_actuators - actual_comp_w)
        # In PCM hold mode, minimal fan power (<= 6W) can be sustained via supercapacitor/MPPT trickle.
        actual_fan_w = min(requested_fan_w, max(6.0, remaining_w))

        cooling_capacity_w = actual_comp_w * self.compressor_cop * efficiency_factor

        # Allocate compressor cooling between chamber pull-down and charging the PCM bank.
        if self.chamber_temp_c > 7.0:
            pcm_charge_share = 0.25
        elif self.chamber_temp_c > 4.0:
            pcm_charge_share = 0.50
        else:
            pcm_charge_share = 0.72

        pcm_charge_w = cooling_capacity_w * pcm_charge_share
        direct_chamber_cool_w = cooling_capacity_w * (1.0 - pcm_charge_share)

        # PCM passive & fan-assisted cooling release into chamber when chamber > PCM temp.
        temp_diff_pcm = max(0.0, self.chamber_temp_c - self.pcm_temp_c)
        fan_boost = 0.45 + 1.15 * (actual_fan_w / self.fan_max_electrical_w)
        pcm_discharge_w = 0.0
        if self.pcm_soc_pct > 1.0 and temp_diff_pcm > 0.2:
            pcm_discharge_w = min(
                95.0,
                temp_diff_pcm * 11.5 * fan_boost * (0.35 + 0.65 * (self.pcm_soc_pct / 100.0)),
            )

        # Update PCM latent energy bank.
        net_pcm_wh = (pcm_charge_w - pcm_discharge_w) * dt_hours
        self.pcm_soc_pct = max(
            0.0,
            min(100.0, self.pcm_soc_pct + (net_pcm_wh / self.pcm_capacity_wh) * 100.0),
        )

        # Heat gains into cold chamber.
        wall_gain_w = max(0.0, ambient_c - self.chamber_temp_c) * self.ua_wall_w_per_c
        door_gain_w = 45.0 if door_open else 0.0
        net_chamber_heat_w = wall_gain_w + respiration_heat_w + door_gain_w - direct_chamber_cool_w - pcm_discharge_w

        delta_temp_c = (net_chamber_heat_w * dt_hours) / self.chamber_thermal_mass_wh_per_c
        self.chamber_temp_c = round(self.chamber_temp_c + delta_temp_c, 3)

        # Relative humidity varies inversely with small temperature shifts and door openings.
        target_rh = 88.0 - (2.0 if door_open else 0.0) - max(0.0, self.chamber_temp_c - 5.0) * 0.6
        self.humidity_pct = round(max(65.0, min(96.0, 0.85 * self.humidity_pct + 0.15 * target_rh)), 2)

        return ChamberState(
            hour=round(hour, 2),
            chamber_temp_c=round(self.chamber_temp_c, 2),
            pcm_soc_pct=round(self.pcm_soc_pct, 2),
            pcm_temp_c=self.pcm_temp_c,
            humidity_pct=self.humidity_pct,
            ambient_temp_c=round(ambient_c, 2),
            solar_voltage_v=solar_v,
            solar_current_a=solar_a,
            solar_power_w=solar_w,
            compressor_power_w=round(actual_comp_w, 2),
            fan_power_w=round(actual_fan_w, 2),
            door_open=door_open,
        )
