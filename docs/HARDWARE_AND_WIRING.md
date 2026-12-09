# Hardware Components & Verilog HDL Controller Reference

## 1. Bill of Materials (BOM)

| # | Component | Role in Solar Chill Nano |
| :--- | :--- | :--- |
| 1 | **Solar Photovoltaic (PV) Panel** | Primary renewable DC power source |
| 2 | **MPPT Charge Controller** | Tracks maximum power point and regulates DC bus power without a chemical battery bank |
| 3 | **Phase Change Material (PCM) Thermal Storage Unit** | Stores cold thermal energy during peak solar hours and releases cooling during cloud cover/night |
| 4 | **DC Compressor** | Variable-duty vapor-compression cooling driver |
| 5 | **Evaporator & Condenser** | Heat absorption inside chamber and rejection to ambient air |
| 6 | **Expansion Valve & Refrigerant Tubing** | Closed-loop refrigeration metering |
| 7 | **Temperature Sensor (`DS18B20`)** | Chamber & PCM thermal sensing |
| 8 | **Humidity Sensor (`DHT22`)** | Monitors chamber relative humidity and redundant temperature |
| 9 | **Solar Power Monitoring (Voltage & Current Sensor)** | Measures MPPT DC bus power for AI power budgeting |
| 10 | **Verilog HDL AI Controller (`rtl/solar_chill_top.v`)** | Hardware FSM, dual PWM driver, anti-short-cycling guard, and fault detector |
| 11 | **LCD / OLED Display & IoT Telemetry Bridge** | Local status readout and cloud dashboard connectivity |
| 12 | **Cooling Fan & Insulated Cold Chamber** | Circulates cold air across PCM and perishable produce |

---

## 2. Verilog Top-Level Port Mapping (`rtl/solar_chill_top.v`)

| Signal | Width | Direction | Function |
| :--- | :--- | :--- | :--- |
| `clk` / `rst` | 1 bit | Input | System clock and synchronous reset |
| `ds18b20_temp_tenths` | 12-bit signed | Input | Chamber temperature in tenths of °C (`45` = `4.5 °C`) |
| `dht22_temp_tenths` | 12-bit signed | Input | Redundant temperature for drift comparison |
| `pcm_temp_tenths` | 12-bit signed | Input | PCM thermal bank core temperature (`-40` = `-4.0 °C`) |
| `solar_power_w` | 10-bit | Input | Measured MPPT solar PV power (`0–1023 W`) |
| `solar_curr_deci_a` | 8-bit | Input | DC current in `0.1 A` units (`120` = `12.0 A`) |
| `door_open` | 1 bit | Input | Chamber reed switch (`1` = door open) |
| `compressor_pwm` / `fan_pwm` | 1 bit | Output | Hardware 0–100% PWM signals for DC compressor and fan |
| `mode` | 2 bits | Output | `00` PCM Charge, `01` Direct Cool, `10` PCM Hold, `11` Standby |
| `fault_active` / `alert_code` | 1 / 2 bits | Output | Predictive alert (`01` drift, `10` overcurrent, `11` door warm) |
