// RoadGuard Live — Analytics Module
function initAnalytics() {
    'use strict';

    const charts = {};
    let analyticsData = null;

    async function loadData() {
        const section = document.getElementById('analytics');
        try {
            analyticsData = await API.getAnalytics();
            renderAll();
        } catch (err) {
            if (section) {
                const grid = section.querySelector('.chart-grid');
                if (grid) grid.innerHTML = '<div class="analytics-error"><i data-lucide="wifi-off"></i><p>Could not load analytics data: ' + err.message + '</p><button class="btn-primary" onclick="initAnalytics()">Retry</button></div>';
                if (typeof lucide !== 'undefined') lucide.createIcons();
            }
        }
    }

    function destroyAll() {
        Object.values(charts).forEach(c => { if (c) c.destroy(); });
        Object.keys(charts).forEach(k => delete charts[k]);
    }

    function renderAll() {
        if (!analyticsData) return;
        destroyAll();
        renderSeverity();
        renderHourly();
        renderWeather();
        renderYearly();
        populateFilters();
        renderSummary();
    }

    /* ---- Severity doughnut ---- */
    function renderSeverity() {
        const ctx = document.getElementById('chart-severity');
        if (!ctx) return;
        const dist = analyticsData.severity_distribution || {};
        const labels = Object.keys(dist);
        const data = Object.values(dist);
        const colors = labels.map(l => CONFIG.SEVERITY_COLORS[l] || '#94A3B8');
        const total = data.reduce((a, b) => a + b, 0);

        charts.severity = new Chart(ctx, {
            type: 'doughnut',
            data: { labels, datasets: [{ data, backgroundColor: colors, borderWidth: 2, borderColor: '#fff' }] },
            options: {
                responsive: true, maintainAspectRatio: false,
                cutout: '65%',
                plugins: {
                    legend: { position: 'bottom', labels: { font: { family: 'Outfit' }, padding: 16 } },
                    tooltip: { callbacks: { label: c => c.label + ': ' + c.parsed + ' (' + ((c.parsed / total) * 100).toFixed(1) + '%)' } }
                }
            },
            plugins: [{
                id: 'centerText',
                beforeDraw(chart) {
                    const { ctx: c, width, height } = chart;
                    c.save();
                    c.font = '700 24px Outfit';
                    c.fillStyle = '#0F172A';
                    c.textAlign = 'center';
                    c.textBaseline = 'middle';
                    c.fillText(total.toLocaleString(), width / 2, height / 2 - 8);
                    c.font = '400 12px Outfit';
                    c.fillStyle = '#475569';
                    c.fillText('Total', width / 2, height / 2 + 14);
                    c.restore();
                }
            }]
        });
    }

    /* ---- Hourly bar ---- */
    function renderHourly() {
        const ctx = document.getElementById('chart-hourly');
        if (!ctx) return;
        const dist = analyticsData.hourly_distribution || {};
        const labels = [];
        const data = [];
        for (let h = 0; h < 24; h++) {
            const ampm = h === 0 ? '12 AM' : h < 12 ? h + ' AM' : h === 12 ? '12 PM' : (h - 12) + ' PM';
            labels.push(ampm);
            data.push(dist[String(h)] || 0);
        }

        charts.hourly = new Chart(ctx, {
            type: 'bar',
            data: { labels, datasets: [{ label: 'Accidents', data, backgroundColor: 'rgba(14,116,144,0.7)', hoverBackgroundColor: '#0E7490', borderRadius: 4 }] },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: {
                    x: { grid: { display: false }, ticks: { font: { size: 10 } } },
                    y: { grid: { color: '#E2E8F0' }, beginAtZero: true }
                }
            }
        });
    }

    /* ---- Weather bar (horizontal) ---- */
    function renderWeather() {
        const ctx = document.getElementById('chart-weather');
        if (!ctx) return;
        const dist = analyticsData.weather_distribution || {};
        const sorted = Object.entries(dist).sort((a, b) => b[1] - a[1]);
        const labels = sorted.map(e => e[0]);
        const data = sorted.map(e => e[1]);
        const tealShades = ['#0E7490', '#0B5F76', '#14B8A6', '#2DD4BF', '#5EEAD4'];

        charts.weather = new Chart(ctx, {
            type: 'bar',
            data: { labels, datasets: [{ label: 'Accidents', data, backgroundColor: tealShades.slice(0, labels.length), borderRadius: 4, barThickness: 28 }] },
            options: {
                indexAxis: 'y',
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { x: { grid: { color: '#E2E8F0' }, beginAtZero: true }, y: { grid: { display: false } } }
            }
        });
    }

    /* ---- Yearly line ---- */
    function renderYearly() {
        const ctx = document.getElementById('chart-yearly');
        if (!ctx) return;
        const dist = analyticsData.yearly_trend || {};
        const labels = Object.keys(dist).sort();
        const data = labels.map(y => dist[y]);

        charts.yearly = new Chart(ctx, {
            type: 'line',
            data: { labels, datasets: [{ label: 'Accidents', data, borderColor: '#0E7490', backgroundColor: 'rgba(14,116,144,0.1)', fill: true, tension: 0.3, pointRadius: 5, pointHoverRadius: 8, pointBackgroundColor: '#0E7490' }] },
            options: {
                responsive: true, maintainAspectRatio: false,
                plugins: { legend: { display: false } },
                scales: { x: { grid: { display: false } }, y: { grid: { color: '#E2E8F0' }, beginAtZero: true } }
            }
        });
    }

    /* ---- Filters ---- */
    function populateFilters() {
        const yearSel = document.getElementById('filter-year');
        const weatherSel = document.getElementById('filter-weather');
        if (yearSel && analyticsData.yearly_trend) {
            yearSel.innerHTML = '<option value="">All Years</option>';
            Object.keys(analyticsData.yearly_trend).sort().forEach(y => {
                yearSel.innerHTML += '<option value="' + y + '">' + y + '</option>';
            });
        }
        if (weatherSel && analyticsData.weather_distribution) {
            weatherSel.innerHTML = '<option value="">All Weather</option>';
            Object.keys(analyticsData.weather_distribution).forEach(w => {
                weatherSel.innerHTML += '<option value="' + w + '">' + w + '</option>';
            });
        }
    }

    /* ---- Summary stats ---- */
    function renderSummary() {
        const container = document.getElementById('analytics-summary');
        if (!container || !analyticsData) return;

        const hourly = analyticsData.hourly_distribution || {};
        let peakHour = 0, peakCount = 0;
        Object.entries(hourly).forEach(([h, c]) => { if (c > peakCount) { peakCount = c; peakHour = parseInt(h); } });
        const peakLabel = peakHour === 0 ? '12 AM' : peakHour < 12 ? peakHour + ' AM' : peakHour === 12 ? '12 PM' : (peakHour - 12) + ' PM';

        const sev = analyticsData.severity_distribution || {};
        let topSev = '', topSevCount = 0;
        Object.entries(sev).forEach(([s, c]) => { if (c > topSevCount) { topSevCount = c; topSev = s; } });

        const weather = analyticsData.weather_distribution || {};
        let worstWeather = '', worstCount = 0;
        Object.entries(weather).forEach(([w, c]) => { if (c > worstCount) { worstCount = c; worstWeather = w; } });

        container.innerHTML =
            '<div class="summary-card"><i data-lucide="clock"></i><div><strong>Peak Hour</strong><p>' + peakLabel + ' (' + peakCount + ' accidents)</p></div></div>' +
            '<div class="summary-card"><i data-lucide="alert-triangle"></i><div><strong>Most Common Severity</strong><p>' + topSev + ' (' + topSevCount + ')</p></div></div>' +
            '<div class="summary-card"><i data-lucide="cloud-rain"></i><div><strong>Worst Weather</strong><p>' + worstWeather + ' (' + worstCount + ')</p></div></div>' +
            '<div class="summary-card"><i data-lucide="bar-chart-3"></i><div><strong>Total Analyzed</strong><p>' + (analyticsData.total_records || 0).toLocaleString() + ' records</p></div></div>';
        if (typeof lucide !== 'undefined') lucide.createIcons();
    }

    // Initialize
    loadData();
}
