// RoadGuard Live — Frontend Application Logic

let severityChart = null;
let chainageChart = null;
let cachedIncidents = [];

// Initialize application on load
document.addEventListener("DOMContentLoaded", () => {
  // Set default form values
  const now = new Date();
  document.getElementById("form-date").value = now.toISOString().split("T")[0];
  const hours = String(now.getHours()).padStart(2, "0");
  const minutes = String(now.getMinutes()).padStart(2, "0");
  document.getElementById("form-time").value = `${hours}:${minutes}`;

  // Initialize icons
  if (window.lucide) {
    lucide.createIcons();
  }

  // Initial data fetch
  refreshData();
});

// Switch active navigation tab
function switchTab(tabId) {
  const tabs = ["triage", "blackspots", "history", "analytics"];
  tabs.forEach(t => {
    const el = document.getElementById(`tab-${t}`);
    const btn = document.getElementById(`tab-btn-${t}`);
    if (t === tabId) {
      el.classList.remove("hidden");
      btn.classList.add("active", "text-cyan-400", "border-cyan-400");
      btn.classList.remove("text-slate-400", "border-transparent");
    } else {
      el.classList.add("hidden");
      btn.classList.remove("active", "text-cyan-400", "border-cyan-400");
      btn.classList.add("text-slate-400", "border-transparent");
    }
  });

  if (tabId === "analytics") {
    renderCharts();
  }
}

// Refresh all system data
async function refreshData() {
  await fetchSystemHealth();
  await fetchIncidents();
  await fetchStats();
  if (window.lucide) {
    lucide.createIcons();
  }
}

// Check backend liveness and model status
async function fetchSystemHealth() {
  try {
    const res = await fetch("/health");
    const data = await res.json();
    const pill = document.getElementById("system-status");
    if (data.status === "ok" && data.model_loaded) {
      pill.innerHTML = `
        <span class="w-2 h-2 rounded-full bg-emerald-500 animate-pulse"></span>
        <span class="text-slate-300 font-medium">Model v${data.model_version} Active</span>
      `;
    } else {
      pill.innerHTML = `
        <span class="w-2 h-2 rounded-full bg-amber-500"></span>
        <span class="text-amber-400 font-medium">Model Offline</span>
      `;
    }
  } catch (err) {
    const pill = document.getElementById("system-status");
    pill.innerHTML = `
      <span class="w-2 h-2 rounded-full bg-red-500"></span>
      <span class="text-red-400 font-medium">API Disconnected</span>
    `;
  }
}

// Collect form input fields into API payload
function getFormData() {
  const v2Val = document.getElementById("form-v2").value;
  return {
    Date: document.getElementById("form-date").value,
    Time_of_Accident: document.getElementById("form-time").value,
    Accident_Location_A: parseInt(document.getElementById("form-location").value, 10),
    Accident_Location_A_Chainage_km: parseFloat(document.getElementById("form-chainage").value),
    Accident_Location_A_Chainage_km_RoadSide: parseInt(document.getElementById("form-roadside").value, 10),
    Road_Feature_E: parseInt(document.getElementById("form-feature").value, 10),
    Road_Condition_F: parseInt(document.getElementById("form-condition").value, 10),
    Weather_Conditions_H: parseInt(document.getElementById("form-weather").value, 10),
    Vehicle_Type_Involved_J_V1: parseInt(document.getElementById("form-v1").value, 10),
    Vehicle_Type_Involved_J_V2: v2Val ? parseInt(v2Val, 10) : null,
    notes: document.getElementById("form-notes").value || null,
  };
}

// Submit incident (either for quick prediction or permanent logging)
async function submitIncident(persist = true) {
  const payload = getFormData();
  if (isNaN(payload.Accident_Location_A_Chainage_km) || payload.Accident_Location_A_Chainage_km < 0) {
    alert("Please enter a valid positive Highway Chainage KM.");
    return;
  }

  const endpoint = persist ? "/api/v1/incidents" : "/api/v1/predict/severity";
  try {
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });

    if (!res.ok) {
      const err = await res.json();
      alert(`Request failed: ${err.detail || "Validation Error"}`);
      return;
    }

    const data = await res.json();
    displayPredictionResult(data);

    if (persist) {
      await fetchIncidents();
      await fetchStats();
      // Brief toast / notice
      const badge = document.getElementById("pred-badge");
      badge.textContent = "Logged & Saved to DB";
      badge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-900/80 text-emerald-300 border border-emerald-700";
    }
  } catch (err) {
    alert(`Network Error: Could not connect to RoadGuard API (${err.message})`);
  }
}

// Update the prediction results card with probabilities & dispatch recommendations
function displayPredictionResult(result) {
  const severity = result.predicted_severity;
  const probs = result.probabilities || {};

  const badge = document.getElementById("pred-badge");
  const label = document.getElementById("severity-label");
  const subtitle = document.getElementById("severity-subtitle");
  const icon = document.getElementById("severity-icon");
  const recBox = document.getElementById("triage-rec");
  const recText = document.getElementById("triage-action-text");

  label.textContent = severity;

  // Format probabilities
  const pFatal = ((probs["Fatal"] || 0) * 100).toFixed(1);
  const pGrievous = ((probs["Grievous Injury"] || 0) * 100).toFixed(1);
  const pMinor = ((probs["Minor Injury"] || 0) * 100).toFixed(1);
  const pNone = ((probs["No Injury"] || 0) * 100).toFixed(1);

  document.getElementById("prob-fatal").textContent = `${pFatal}%`;
  document.getElementById("bar-fatal").style.width = `${pFatal}%`;

  document.getElementById("prob-grievous").textContent = `${pGrievous}%`;
  document.getElementById("bar-grievous").style.width = `${pGrievous}%`;

  document.getElementById("prob-minor").textContent = `${pMinor}%`;
  document.getElementById("bar-minor").style.width = `${pMinor}%`;

  document.getElementById("prob-none").textContent = `${pNone}%`;
  document.getElementById("bar-none").style.width = `${pNone}%`;

  // Apply styling and triage protocol based on severity tier
  if (severity === "Fatal") {
    badge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-red-950 text-red-300 border border-red-800 animate-pulse";
    badge.textContent = "CRITICAL / FATAL RISK";
    icon.className = "w-16 h-16 rounded-2xl mx-auto flex items-center justify-center mb-3 bg-red-600 text-white shadow-lg shadow-red-600/40";
    icon.innerHTML = '<i data-lucide="skull" class="w-8 h-8"></i>';
    subtitle.textContent = "Critical collision profile with high casualty likelihood";
    recBox.className = "mt-5 p-3.5 rounded-xl bg-red-950/60 border border-red-800/80 text-xs space-y-1.5";
    recText.textContent = "IMMEDIATE DISPATCH: Mobilize Advanced Life Support (ALS) Trauma Unit, Notify District Medical Center, Dispatch Police Highway Patrol & Accident Investigator.";
  } else if (severity === "Grievous Injury") {
    badge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-orange-950 text-orange-300 border border-orange-800";
    badge.textContent = "HIGH SEVERITY TRAUMA";
    icon.className = "w-16 h-16 rounded-2xl mx-auto flex items-center justify-center mb-3 bg-orange-600 text-white shadow-lg shadow-orange-600/40";
    icon.innerHTML = '<i data-lucide="alert-octagon" class="w-8 h-8"></i>';
    subtitle.textContent = "Severe impact with probable bone fractures or internal trauma";
    recBox.className = "mt-5 p-3.5 rounded-xl bg-orange-950/60 border border-orange-800/80 text-xs space-y-1.5";
    recText.textContent = "HIGH PRIORITY DISPATCH: Dispatch ALS Ambulance equipped with extrication tools, Alert nearest Hospital Emergency Room, Deploy Traffic Safety Diversion.";
  } else if (severity === "Minor Injury") {
    badge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-yellow-950 text-yellow-300 border border-yellow-800";
    badge.textContent = "MODERATE / MINOR";
    icon.className = "w-16 h-16 rounded-2xl mx-auto flex items-center justify-center mb-3 bg-yellow-600 text-white shadow-lg shadow-yellow-600/40";
    icon.innerHTML = '<i data-lucide="shield-alert" class="w-8 h-8"></i>';
    subtitle.textContent = "Superficial injuries, road rash, or minor vehicle impact";
    recBox.className = "mt-5 p-3.5 rounded-xl bg-yellow-950/60 border border-yellow-800/80 text-xs space-y-1.5";
    recText.textContent = "STANDARD DISPATCH: Dispatch Basic Life Support (BLS) Ambulance, Road Patrol unit for scene assessment, and Towing Service.";
  } else {
    badge.className = "px-2.5 py-0.5 rounded-full text-xs font-bold bg-emerald-950 text-emerald-300 border border-emerald-800";
    badge.textContent = "LOW RISK / NO INJURY";
    icon.className = "w-16 h-16 rounded-2xl mx-auto flex items-center justify-center mb-3 bg-emerald-600 text-white shadow-lg shadow-emerald-600/40";
    icon.innerHTML = '<i data-lucide="check-circle" class="w-8 h-8"></i>';
    subtitle.textContent = "Vehicle damage only; zero immediate casualties predicted";
    recBox.className = "mt-5 p-3.5 rounded-xl bg-emerald-950/60 border border-emerald-800/80 text-xs space-y-1.5";
    recText.textContent = "ROUTINE DISPATCH: Dispatch Highway Patrol Towing Crane and Road Surface Sweeper for debris clearance.";
  }

  if (window.lucide) {
    lucide.createIcons();
  }
}

// Fetch historical incidents from database
async function fetchIncidents() {
  const sevFilter = document.getElementById("filter-severity").value;
  let url = "/api/v1/incidents?limit=100";
  if (sevFilter) {
    url += `&severity=${encodeURIComponent(sevFilter)}`;
  }

  try {
    const res = await fetch(url);
    const data = await res.json();
    cachedIncidents = data;
    renderIncidentsTable(data);
    renderCorridorMap(data);
  } catch (err) {
    console.error("Failed to load incidents:", err);
  }
}

// Populate the incident registry table
function renderIncidentsTable(incidents) {
  const tbody = document.getElementById("incidents-tbody");
  if (!incidents || incidents.length === 0) {
    tbody.innerHTML = `<tr><td colspan="8" class="text-center py-8 text-slate-500">No incident records found.</td></tr>`;
    return;
  }

  tbody.innerHTML = incidents.map(inc => {
    let sevClass = "bg-slate-800 text-slate-300";
    if (inc.predicted_severity === "Fatal") sevClass = "bg-red-950 text-red-400 border border-red-800";
    else if (inc.predicted_severity === "Grievous Injury") sevClass = "bg-orange-950 text-orange-400 border border-orange-800";
    else if (inc.predicted_severity === "Minor Injury") sevClass = "bg-yellow-950 text-yellow-400 border border-yellow-800";
    else if (inc.predicted_severity === "No Injury") sevClass = "bg-emerald-950 text-emerald-400 border border-emerald-800";

    const v2Text = inc.vehicle_type_2 ? ` & V${inc.vehicle_type_2}` : " (Single)";

    return `
      <tr class="hover:bg-slate-800/60 transition">
        <td class="py-3 px-4 font-mono text-cyan-400 font-semibold">#${inc.id}</td>
        <td class="py-3 px-4">${inc.accident_date} <span class="text-slate-500 text-[11px]">${inc.time_of_accident}</span></td>
        <td class="py-3 px-4 font-mono font-bold text-slate-200">KM ${inc.chainage_km.toFixed(1)}</td>
        <td class="py-3 px-4">Vehicle ${inc.vehicle_type_1}${v2Text}</td>
        <td class="py-3 px-4 text-slate-400">W-${inc.weather_condition} / R-${inc.road_condition}</td>
        <td class="py-3 px-4"><span class="px-2 py-0.5 rounded-full font-semibold text-[11px] ${sevClass}">${inc.predicted_severity}</span></td>
        <td class="py-3 px-4"><span class="capitalize text-slate-400">${inc.status}</span></td>
        <td class="py-3 px-4 text-slate-400 truncate max-w-xs">${inc.notes || "—"}</td>
      </tr>
    `;
  }).join("");
}

// Render the corridor blackspot map pins
function renderCorridorMap(incidents) {
  const container = document.getElementById("corridor-markers");
  if (!container) return;

  const minKm = 100;
  const maxKm = 300;
  const range = maxKm - minKm;

  container.innerHTML = incidents.map(inc => {
    let km = inc.chainage_km;
    if (km < minKm) km = minKm;
    if (km > maxKm) km = maxKm;
    const pct = ((km - minKm) / range) * 100;

    let color = "bg-yellow-400 shadow-yellow-500/50";
    if (inc.predicted_severity === "Fatal") color = "bg-red-500 shadow-red-500/80 animate-ping-slow";
    else if (inc.predicted_severity === "Grievous Injury") color = "bg-orange-500 shadow-orange-500/70";
    else if (inc.predicted_severity === "No Injury") color = "bg-emerald-400 shadow-emerald-500/50";

    return `
      <div class="corridor-marker absolute -translate-x-1/2 cursor-pointer group" style="left: ${pct}%">
        <div class="w-3.5 h-3.5 rounded-full ${color} shadow-md border-2 border-slate-900"></div>
        <div class="absolute bottom-6 left-1/2 -translate-x-1/2 hidden group-hover:block bg-slate-900 border border-slate-700 text-slate-200 text-[10px] py-1 px-2 rounded-md whitespace-nowrap shadow-xl z-40">
          KM ${inc.chainage_km.toFixed(1)} &bull; ${inc.predicted_severity}
        </div>
      </div>
    `;
  }).join("");
}

// Fetch aggregate statistics
async function fetchStats() {
  try {
    const res = await fetch("/api/v1/stats");
    const data = await res.json();

    document.getElementById("stat-total-incidents").textContent = data.total_incidents;
    const critical = (data.severity_breakdown["Fatal"] || 0) + (data.severity_breakdown["Grievous Injury"] || 0);
    document.getElementById("stat-critical-cases").textContent = critical;

    // Render blackspot cluster table
    const bTable = document.getElementById("blackspots-tbody");
    if (bTable && data.high_risk_chainages) {
      bTable.innerHTML = data.high_risk_chainages.map(bs => `
        <tr class="hover:bg-slate-800/60">
          <td class="py-2.5 px-4 font-mono font-bold text-cyan-400">KM ${bs.chainage_km.toFixed(0)} Sector</td>
          <td class="py-2.5 px-4 font-bold text-slate-200">${bs.count} Collisions</td>
          <td class="py-2.5 px-4"><span class="px-2 py-0.5 rounded text-[10px] font-semibold bg-red-950 text-red-300 border border-red-800">High Blackspot Risk</span></td>
          <td class="py-2.5 px-4 text-slate-400">Intersection / Speed Transition</td>
          <td class="py-2.5 px-4 text-slate-300">Deploy Speed Camera & Rumble Strips</td>
        </tr>
      `).join("");
    }
  } catch (err) {
    console.error("Failed to load statistics:", err);
  }
}

// Render Chart.js visual charts
function renderCharts() {
  if (!window.Chart || cachedIncidents.length === 0) return;

  // 1. Severity Distribution Donut
  const counts = { "Fatal": 0, "Grievous Injury": 0, "Minor Injury": 0, "No Injury": 0 };
  cachedIncidents.forEach(inc => {
    if (counts[inc.predicted_severity] !== undefined) {
      counts[inc.predicted_severity]++;
    }
  });

  const ctxSev = document.getElementById("chart-severity");
  if (ctxSev) {
    if (severityChart) severityChart.destroy();
    severityChart = new Chart(ctxSev, {
      type: "doughnut",
      data: {
        labels: Object.keys(counts),
        datasets: [{
          data: Object.values(counts),
          backgroundColor: ["#ef4444", "#f97316", "#eab308", "#22c55e"],
          borderColor: "#0f172a",
          borderWidth: 2,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: { position: "right", labels: { color: "#94a3b8", font: { size: 11 } } }
        }
      }
    });
  }

  // 2. Chainage Bar Chart
  const bins = { "100-150 KM": 0, "151-200 KM": 0, "201-250 KM": 0, "251-300 KM": 0 };
  cachedIncidents.forEach(inc => {
    const k = inc.chainage_km;
    if (k <= 150) bins["100-150 KM"]++;
    else if (k <= 200) bins["151-200 KM"]++;
    else if (k <= 250) bins["201-250 KM"]++;
    else bins["251-300 KM"]++;
  });

  const ctxCh = document.getElementById("chart-chainage");
  if (ctxCh) {
    if (chainageChart) chainageChart.destroy();
    chainageChart = new Chart(ctxCh, {
      type: "bar",
      data: {
        labels: Object.keys(bins),
        datasets: [{
          label: "Crashes",
          data: Object.values(bins),
          backgroundColor: "#0284c7",
          borderRadius: 6,
        }]
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        scales: {
          y: { grid: { color: "#334155" }, ticks: { color: "#94a3b8" } },
          x: { grid: { display: false }, ticks: { color: "#94a3b8" } }
        },
        plugins: {
          legend: { display: false }
        }
      }
    });
  }
}
