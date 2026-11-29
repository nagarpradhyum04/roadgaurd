// RoadGuard Live — Dashboard Module
function initDashboard() {
    'use strict';

    let map = null;
    let markerGroup = null;
    let pollTimer = null;

    /* ---- Demo sensor data ---- */
    const DEMO_DEVICES = ['ESP32-NH44-KM150', 'ESP32-NH44-KM280', 'ESP32-NH44-KM412'];
    function demoSensorRow(dev) {
        return {
            device_id: dev,
            speed_kmh: (40 + Math.random() * 60).toFixed(0),
            vibration_level: (1 + Math.random() * 9).toFixed(1),
            impact_detected: Math.random() < 0.08,
            timestamp: new Date().toISOString(),
            _demo: true
        };
    }

    /* ---- NH-44 corridor approximation (Delhi → Chennai) ---- */
    function chainageToLatLng(km) {
        const startLat = 28.6, endLat = 13.08, startLng = 77.22, endLng = 80.27;
        const maxKm = 500;
        const frac = Math.min(km / maxKm, 1);
        return [startLat + (endLat - startLat) * frac, startLng + (endLng - startLng) * frac];
    }

    /* ---- Map ---- */
    function initMap() {
        const container = document.getElementById('dashboard-map');
        if (!container || map) return;
        map = L.map('dashboard-map', { scrollWheelZoom: false }).setView(CONFIG.MAP.center, CONFIG.MAP.zoom);
        L.tileLayer(CONFIG.MAP.tileUrl, { attribution: CONFIG.MAP.attribution, maxZoom: 18 }).addTo(map);
        markerGroup = L.layerGroup().addTo(map);
        loadIncidentMarkers();
    }

    async function loadIncidentMarkers() {
        try {
            const incidents = await API.getIncidents('limit=100');
            if (markerGroup) markerGroup.clearLayers();
            incidents.forEach(inc => {
                const ll = chainageToLatLng(inc.chainage_km);
                const color = CONFIG.SEVERITY_COLORS[inc.predicted_severity] || '#94A3B8';
                const marker = L.circleMarker(ll, { radius: 7, fillColor: color, color: '#fff', weight: 1.5, fillOpacity: 0.85 });
                marker.bindPopup('<strong>' + inc.predicted_severity + '</strong><br>Chainage: ' + inc.chainage_km + ' km<br>' + (inc.accident_date || ''));
                markerGroup.addLayer(marker);
            });
            // If no incidents, add sample markers
            if (incidents.length === 0) addDemoMarkers();
        } catch (_) {
            addDemoMarkers();
        }
    }

    function addDemoMarkers() {
        if (!markerGroup) return;
        const demos = [
            { km: 150, severity: 'Fatal' }, { km: 180, severity: 'Minor Injury' },
            { km: 250, severity: 'Grievous Injury' }, { km: 310, severity: 'No Injury' },
            { km: 412, severity: 'Minor Injury' }, { km: 90, severity: 'Fatal' }
        ];
        demos.forEach(d => {
            const ll = chainageToLatLng(d.km);
            const color = CONFIG.SEVERITY_COLORS[d.severity] || '#94A3B8';
            const marker = L.circleMarker(ll, { radius: 7, fillColor: color, color: '#fff', weight: 1.5, fillOpacity: 0.85 });
            marker.bindPopup('<strong>' + d.severity + '</strong> (Demo)<br>Chainage: ' + d.km + ' km');
            markerGroup.addLayer(marker);
        });
    }

    /* ---- KPIs ---- */
    async function updateKPIs() {
        try {
            const stats = await API.getStats();
            setText('kpi-incidents', stats.total_incidents || 0);
            const bd = stats.severity_breakdown || {};
            const zones = (bd['Fatal'] || 0) + (bd['Grievous Injury'] || 0);
            setText('kpi-zones', zones);
        } catch (_) {
            setText('kpi-incidents', '—');
            setText('kpi-zones', '—');
        }
        try {
            const sensors = await API.getSensorLatest();
            setText('kpi-sensors', sensors.length || 0);
        } catch (_) {
            setText('kpi-sensors', '3');
        }
        try {
            const risk = await API.getRiskLive();
            const el = document.getElementById('kpi-risk');
            if (el) {
                el.textContent = risk.risk_score;
                el.className = 'kpi-value risk-' + risk.risk_level.toLowerCase();
            }
            updateRiskGauge(risk.risk_score, risk.risk_level);
        } catch (_) {
            setText('kpi-risk', '15');
            updateRiskGauge(15, 'Low');
        }
    }

    function setText(id, val) {
        const el = document.getElementById(id);
        if (el) el.textContent = val;
    }

    /* ---- Sensor table ---- */
    async function updateSensorTable() {
        const tbody = document.querySelector('#sensor-table tbody');
        if (!tbody) return;
        let data = [];
        try {
            data = await API.getSensorLatest();
        } catch (_) {}
        if (!data || data.length === 0) {
            data = DEMO_DEVICES.map(demoSensorRow);
        }
        tbody.innerHTML = data.slice(0, 10).map(r => {
            const badge = r.impact_detected
                ? '<span class="badge badge-danger">Yes</span>'
                : '<span class="badge badge-success">No</span>';
            const label = r._demo ? ' <small>(Demo)</small>' : '';
            const time = r.timestamp ? new Date(r.timestamp).toLocaleTimeString() : '—';
            return '<tr><td>' + r.device_id + label + '</td><td>' + r.speed_kmh + '</td><td>' + (r.vibration_level || '—') + '</td><td>' + badge + '</td><td>' + time + '</td></tr>';
        }).join('');
    }

    /* ---- Alerts feed ---- */
    async function updateAlerts() {
        const feed = document.getElementById('alerts-feed');
        if (!feed) return;
        let alerts = [];
        try {
            alerts = await API.getAlerts();
        } catch (_) {}
        if (!alerts || alerts.length === 0) {
            feed.innerHTML = '<div class="alert-item alert-info"><i data-lucide="check-circle"></i> No active alerts. All systems normal.</div>';
            if (typeof lucide !== 'undefined') lucide.createIcons();
            return;
        }
        feed.innerHTML = alerts.map(a => {
            const cls = a.severity === 'critical' ? 'alert-danger' : 'alert-warning';
            const icon = a.severity === 'critical' ? 'alert-triangle' : 'alert-circle';
            const time = a.timestamp ? new Date(a.timestamp).toLocaleTimeString() : '';
            return '<div class="alert-item ' + cls + '"><div class="alert-header"><i data-lucide="' + icon + '"></i><strong>' + a.message + '</strong></div><small>' + a.device_id + ' &bull; ' + time + '</small></div>';
        }).join('');
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    /* ---- Risk gauge (SVG) ---- */
    function updateRiskGauge(score, level) {
        const container = document.getElementById('risk-gauge');
        if (!container) return;
        const r = 60, cx = 80, cy = 80, sw = 12;
        const circ = 2 * Math.PI * r;
        const pct = Math.min(score / 100, 1);
        const offset = circ * (1 - pct);
        let color = '#10B981';
        if (score > 75) color = '#EF4444';
        else if (score > 50) color = '#F59E0B';
        else if (score > 25) color = '#F59E0B';

        container.innerHTML =
            '<svg width="160" height="160" viewBox="0 0 160 160">' +
            '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="#E2E8F0" stroke-width="' + sw + '"/>' +
            '<circle cx="' + cx + '" cy="' + cy + '" r="' + r + '" fill="none" stroke="' + color + '" stroke-width="' + sw + '" stroke-linecap="round" stroke-dasharray="' + circ + '" stroke-dashoffset="' + offset + '" transform="rotate(-90 ' + cx + ' ' + cy + ')" style="transition:stroke-dashoffset .8s ease"/>' +
            '<text x="' + cx + '" y="' + (cy - 5) + '" text-anchor="middle" font-size="28" font-weight="700" fill="' + color + '">' + score + '</text>' +
            '<text x="' + cx + '" y="' + (cy + 18) + '" text-anchor="middle" font-size="13" fill="#475569">' + level + '</text>' +
            '</svg>';
    }

    /* ---- Polling ---- */
    function startPolling() {
        async function poll() {
            await Promise.allSettled([updateKPIs(), updateSensorTable(), updateAlerts()]);
        }
        poll();
        pollTimer = setInterval(poll, CONFIG.REFRESH_INTERVAL);
    }

    /* ---- Init ---- */
    initMap();
    startPolling();
}
