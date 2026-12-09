# Solar Chill Nano — AI-Optimized, Battery-Free Cold Storage for Rural MSMEs

> **Project Domain:** Renewable Resources &nbsp;·&nbsp; **Functional Domain:** Verilog HDL Embedded Hardware & AI IoT &nbsp;·&nbsp; **MSME Idea Hackathon 5.0 Proposal**

**Solar Chill Nano** is an AI-optimized, **battery-free** solar-powered cold storage system designed for rural and semi-urban micro, small, and medium enterprises (MSMEs), smallholder farmers, Farmer Producer Organizations (FPOs), dairy collection centers, fisheries, pharmacies, retail/kirana stores, mobile vendors, and women Self-Help Groups (SHGs). Instead of costly, maintenance-intensive chemical battery banks, it couples **Solar PV + MPPT** with **Phase Change Material (PCM) Thermal Energy Storage**, a **Verilog HDL hardware controller (`rtl/`)**, a Python **AI Energy Management simulation engine (`ai_engine/`)**, and a real-time **IoT cloud dashboard (`dashboard/`)**.

---

## System Architecture

```mermaid
flowchart TD
    PV["Solar PV Panels"] -->|DC Output| MPPT["MPPT / Power Controller"]
    MPPT -->|DC Power| RTL["Verilog HDL AI Controller (solar_chill_top)"]

    S1["DS18B20 Temp Sensor"] -->|Signal| RTL
    S2["DHT22 Humidity Sensor"] -->|Signal| RTL
    S3["Solar Voltage & Current"] -->|Signal| RTL

    RTL -->|Thermal Control| PCM["PCM Thermal Storage Unit"]
    RTL -->|PWM / Duty Cycle| COOL["Cooling Controller (DC Compressor & Fan Driver)"]
    COOL --> REF["Refrigeration Loop (Compressor -> Condenser -> Expansion Valve -> Evaporator)"]

    PCM --> CHAMBER["Cold Storage Chamber (Fruits, Vegetables, Dairy, Fisheries, Pharma)"]
    REF --> CHAMBER

    RTL <-->|Telemetry| CLOUD["IoT Cloud Server (dashboard/server.py)"]
    CLOUD --> UI["Web Dashboard & Community Ledger"]
```

---

## Repository Structure

```text
solar-chill-nano/
├── README.md                          # Project overview, architecture, and quickstart
├── .gitignore                         # Python, Verilog simulation, IDE, and database ignores
├── docs/
│   ├── PROJECT_DETAILS.md             # Complete project report (proposal, methodology, literature, market & outcomes)
│   ├── HARDWARE_AND_WIRING.md         # Component list (BOM) and Verilog HDL port mapping
│   └── FIELD_TESTING_PLAN.md          # Testing objectives and 6 field test cases
├── rtl/
│   ├── solar_chill_ai_fsm.v           # Battery-free AI/PCM dispatch FSM + anti-short-cycling guard
│   ├── pwm_driver.v                   # 0-100% hardware PWM driver for DC compressor and fan
│   ├── maintenance_monitor.v          # Sensor drift, overcurrent, and door-warm fault comparator
│   └── solar_chill_top.v              # Top-level Verilog HDL hardware controller
├── tb/
│   └── solar_chill_tb.v               # Verilog simulation testbench
├── ai_engine/
│   ├── __init__.py
│   ├── presets.py                     # Storage presets (Fruits/Veg, Dairy, Fisheries, Flowers, Pharma)
│   ├── thermal_model.py               # Battery-free Solar PV + PCM + Cold Chamber thermal physics model
│   ├── optimizer.py                   # AI cooling optimizer & predictive maintenance anomaly detector
│   └── cli.py                         # 24-hour simulation CLI (Fixed Cycle vs AI+PCM comparison)
├── dashboard/
│   ├── server.py                      # Python HTTP + SQLite IoT telemetry server & REST API
│   └── static/
│       ├── index.html                 # Web monitoring dashboard & community pay-per-use ledger UI
│       ├── styles.css                 # Responsive styling
│       └── app.js                     # Live telemetry polling, 24h simulation chart, preset & booking controls
└── tests/
    └── test_field_plan.py             # Automated suite covering all 6 Field Testing Plan test cases
```

---

## Quickstart

### 1. Run the Automated Field Testing Suite (Python 3.10+)

```powershell
python -m unittest discover -s tests -v
```

### 2. Run a 24-Hour AI vs. Fixed-Cycle Simulation

```powershell
python -m ai_engine.cli --preset fruits_veg --ambient-peak 38
```

### 3. Launch the IoT Monitoring Web Dashboard

```powershell
python -m dashboard.server --port 8080
```

Then open `http://127.0.0.1:8080` in your browser to view live telemetry, run a 24-hour battery-free solar simulation, switch storage presets, and record FPO/SHG pay-per-use bookings.

### 4. Simulate / Synthesize Verilog HDL Controller

Load `rtl/*.v` and `tb/solar_chill_tb.v` in Xilinx Vivado, ModelSim, or Icarus Verilog.
