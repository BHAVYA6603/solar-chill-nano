# Field Testing Plan

Field verification plan for the Solar Chill Nano battery-free cold storage system.

## Testing Objectives

1. Verify temperature & humidity monitoring (`DS18B20` and `DHT22`).
2. Validate AI-based cooling optimization across solar irradiance variations.
3. Test solar-powered, battery-free operation backed by PCM thermal storage.
4. Check IoT/cloud connectivity (`ThingSpeak` / `Blynk` / Dashboard REST API).
5. Evaluate cooling efficiency, power consumption, and predictive fault detection.

---

## Field Test Cases & Automated Verification Mapping

| Test ID | Test Case | Acceptance Criteria | Automated Test |
| :--- | :--- | :--- | :--- |
| `TC-01` | **Temperature & Humidity Test** | `DS18B20` and `DHT22` readings stay within calibrated bounds; sensor divergence > `2.5 °C` triggers predictive sensor-drift alert. | `tests/test_field_plan.py::FieldTestingPlanSuite::test_tc01_temperature_and_humidity_monitoring` |
| `TC-02` | **Solar PV Output Test** | Solar voltage/current readings produce accurate DC power (`W`), zero output at night, and peak output at midday under MPPT tracking. | `tests/test_field_plan.py::FieldTestingPlanSuite::test_tc02_solar_pv_output` |
| `TC-03` | **Cooling Performance Test** | Chamber pulls down into target commodity temperature band (`2–8 °C` for fruits/vegetables; `2–4 °C` for dairy) and sustains hold via PCM overnight. | `tests/test_field_plan.py::FieldTestingPlanSuite::test_tc03_cooling_performance` |
| `TC-04` | **AI Optimization Test** | AI + PCM controller achieves lower energy waste / higher thermal stability and higher PCM utilization than a naive fixed-cycle baseline. | `tests/test_field_plan.py::FieldTestingPlanSuite::test_tc04_ai_optimization` |
| `TC-05` | **IoT Communication Test** | Telemetry payloads post cleanly to the IoT API, persist in SQLite storage, and render in dashboard status/history endpoints. | `tests/test_field_plan.py::FieldTestingPlanSuite::test_tc05_iot_communication` |
| `TC-06` | **Reliability & Power Test** | System survives low-solar/cloud transients without battery failure, enforces anti-short-cycling compressor protection, and raises maintenance alerts on anomalies. | `tests/test_field_plan.py::FieldTestingPlanSuite::test_tc06_reliability_and_power` |

Run all field-plan verification tests:

```powershell
python -m unittest discover -s tests -v
```
