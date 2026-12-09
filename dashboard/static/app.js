async function fetchJson(url, options) {
  const res = await fetch(url, options);
  if (!res.ok) throw new Error(`Request failed: ${res.status}`);
  return res.json();
}

function drawChart(records) {
  const canvas = document.getElementById("telemetry-chart");
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (!records || records.length < 2) return;

  const padL = 42, padR = 20, padT = 20, padB = 30;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;
  const maxY = 20;

  ctx.strokeStyle = "#e2e8f0";
  ctx.lineWidth = 1;
  ctx.font = "11px sans-serif";
  ctx.fillStyle = "#64748b";
  for (let yVal = 0; yVal <= maxY; yVal += 5) {
    const y = padT + plotH - (yVal / maxY) * plotH;
    ctx.beginPath();
    ctx.moveTo(padL, y);
    ctx.lineTo(w - padR, y);
    ctx.stroke();
    ctx.fillText(String(yVal), 10, y + 4);
  }

  function plotSeries(color, valueFn) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.2;
    ctx.beginPath();
    records.forEach((rec, idx) => {
      const x = padL + (idx / (records.length - 1)) * plotW;
      const clamped = Math.max(0, Math.min(maxY, valueFn(rec)));
      const y = padT + plotH - (clamped / maxY) * plotH;
      if (idx === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  }

  plotSeries("#f59e0b", (r) => r.solar_power_w / 20.0);
  plotSeries("#16a34a", (r) => r.pcm_soc_pct / 10.0);
  plotSeries("#2563eb", (r) => r.chamber_temp_c);
}

async function refreshDashboard() {
  const [statusData, histData, bookingData] = await Promise.all([
    fetchJson("/api/status"),
    fetchJson("/api/history?limit=96"),
    fetchJson("/api/bookings"),
  ]);

  const select = document.getElementById("preset-select");
  if (!select.options.length) {
    Object.entries(statusData.available_presets).forEach(([key, label]) => {
      const opt = document.createElement("option");
      opt.value = key;
      opt.textContent = label;
      select.appendChild(opt);
    });
  }
  select.value = statusData.preset.key;

  const latest = statusData.latest;
  if (latest) {
    document.getElementById("kpi-temp").textContent = `${latest.chamber_temp_c.toFixed(1)} °C`;
    document.getElementById("kpi-humidity").textContent = `${latest.humidity_pct.toFixed(1)} %`;
    document.getElementById("kpi-pcm").textContent = `${latest.pcm_soc_pct.toFixed(1)} %`;
    document.getElementById("kpi-pcm-temp").textContent = `PCM Core: ${latest.pcm_temp_c.toFixed(1)} °C`;
    document.getElementById("kpi-solar").textContent = `${latest.solar_power_w.toFixed(1)} W`;
    document.getElementById("kpi-vc").textContent = `${latest.solar_voltage_v.toFixed(1)} V / ${latest.solar_current_a.toFixed(1)} A`;
    document.getElementById("kpi-mode").textContent = latest.mode;
    document.getElementById("kpi-duty").textContent = `Comp: ${latest.compressor_duty_pct}% | Fan: ${latest.fan_duty_pct}%`;
    document.getElementById("kpi-alert").textContent = latest.alert_code;
  }

  document.getElementById("kpi-band").textContent = `Target: ${statusData.preset.target_min_c}–${statusData.preset.target_max_c} °C`;
  document.getElementById("kpi-hum-band").textContent = `Target: ${statusData.preset.humidity_min_pct}–${statusData.preset.humidity_max_pct} %`;
  document.getElementById("kpi-crates").textContent = `Shared Crates: ${statusData.total_crates}`;

  drawChart(histData.records);

  const tbody = document.getElementById("bookings-body");
  tbody.innerHTML = "";
  bookingData.bookings.forEach((b) => {
    const tr = document.createElement("tr");
    tr.innerHTML = `<td>${b.beneficiary_name}</td><td>${b.role_group}</td><td>${b.commodity}</td><td>${b.crates}</td><td>₹${b.fee_inr.toFixed(0)}</td>`;
    tbody.appendChild(tr);
  });
}

document.getElementById("sim-btn").addEventListener("click", async () => {
  const preset = document.getElementById("preset-select").value;
  const result = await fetchJson("/api/simulate", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ preset, ambient_peak_c: 38.0 }),
  });
  const ai = result.comparison.ai_optimized;
  const fx = result.comparison.fixed_cycle;
  document.getElementById("sim-comparison").textContent =
    `AI: ${ai.total_energy_wh} Wh (${ai.in_band_pct}% in-band) vs Fixed: ${fx.total_energy_wh} Wh`;
  await refreshDashboard();
});

document.getElementById("preset-select").addEventListener("change", async (e) => {
  await fetchJson("/api/preset", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ preset: e.target.value }),
  });
  await refreshDashboard();
});

document.getElementById("booking-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    beneficiary_name: document.getElementById("b-name").value,
    role_group: document.getElementById("b-group").value,
    commodity: document.getElementById("b-commodity").value,
    crates: Number(document.getElementById("b-crates").value),
  };
  await fetchJson("/api/bookings", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  e.target.reset();
  await refreshDashboard();
});

refreshDashboard();
setInterval(refreshDashboard, 10000);
