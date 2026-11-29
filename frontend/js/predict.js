// RoadGuard Live — Severity Prediction Module
function initPredict() {
    'use strict';

    let probChart = null;
    let optionsData = null;

    async function buildForm() {
        const form = document.getElementById('predict-form');
        if (!form) return;

        // Fetch options and field definitions
        try {
            optionsData = await API.getOptions();
        } catch (_) {
            optionsData = {
                road_features: [{ code: 1, label: 'Straight Road' }, { code: 2, label: 'Curved Section' }, { code: 3, label: 'Bridge / Flyover' }, { code: 4, label: 'Intersection / T-Junction' }, { code: 5, label: 'Culvert / Underpass' }],
                road_conditions: [{ code: 1, label: 'Dry / Normal' }, { code: 2, label: 'Wet / Slippery' }, { code: 3, label: 'Potholed / Damaged' }, { code: 4, label: 'Under Construction' }, { code: 5, label: 'Flooded / Waterlogged' }],
                weather_conditions: [{ code: 1, label: 'Clear / Sunny' }, { code: 2, label: 'Overcast / Cloudy' }, { code: 3, label: 'Rain / Drizzle' }, { code: 4, label: 'Heavy Rain / Storm' }, { code: 5, label: 'Fog / Mist / Smoke' }],
                vehicle_types: [{ code: 1, label: 'Two Wheeler' }, { code: 2, label: 'Auto Rickshaw' }, { code: 3, label: 'Car / SUV' }, { code: 4, label: 'LCV / Van' }, { code: 5, label: 'Heavy Bus' }, { code: 6, label: 'Heavy Truck' }, { code: 7, label: 'Tractor / Construction' }]
            };
        }

        const now = new Date();
        const dateStr = now.toISOString().slice(0, 10);
        const timeStr = now.toTimeString().slice(0, 5);

        const fields = [
            { name: 'Date', label: 'Date of Accident', type: 'date', value: dateStr, required: true },
            { name: 'Time_of_Accident', label: 'Time of Accident', type: 'time', value: timeStr, required: true },
            { name: 'Accident_Location_A', label: 'Highway Segment Code', type: 'number', value: 2, min: 1, required: true },
            { name: 'Accident_Location_A_Chainage_km', label: 'Chainage (km)', type: 'number', step: 0.1, min: 0, placeholder: 'e.g. 250.4', required: true },
            { name: 'Accident_Location_A_Chainage_km_RoadSide', label: 'Road Side', type: 'select', options: [{ code: 1, label: 'Left Side' }, { code: 2, label: 'Right Side' }], required: true },
            { name: 'Road_Feature_E', label: 'Road Feature', type: 'select', source: 'road_features', required: true },
            { name: 'Road_Condition_F', label: 'Road Condition', type: 'select', source: 'road_conditions', required: true },
            { name: 'Weather_Conditions_H', label: 'Weather Conditions', type: 'select', source: 'weather_conditions', required: true },
            { name: 'Vehicle_Type_Involved_J_V1', label: 'Primary Vehicle Type', type: 'select', source: 'vehicle_types', required: true },
            { name: 'Vehicle_Type_Involved_J_V2', label: 'Second Vehicle Type (optional)', type: 'select', source: 'vehicle_types', nullable: true }
        ];

        let html = '';
        fields.forEach(f => {
            html += '<div class="form-group">';
            html += '<label for="field-' + f.name + '">' + f.label + (f.required ? ' *' : '') + '</label>';

            if (f.type === 'select') {
                const opts = f.options || (f.source && optionsData[f.source]) || [];
                html += '<select id="field-' + f.name + '" name="' + f.name + '"' + (f.required ? ' required' : '') + '>';
                if (f.nullable) html += '<option value="">None / No second vehicle</option>';
                opts.forEach(o => { html += '<option value="' + o.code + '">' + o.label + '</option>'; });
                html += '</select>';
            } else {
                html += '<input type="' + f.type + '" id="field-' + f.name + '" name="' + f.name + '"';
                if (f.value !== undefined) html += ' value="' + f.value + '"';
                if (f.min !== undefined) html += ' min="' + f.min + '"';
                if (f.step) html += ' step="' + f.step + '"';
                if (f.placeholder) html += ' placeholder="' + f.placeholder + '"';
                if (f.required) html += ' required';
                html += '>';
            }
            html += '</div>';
        });
        html += '<button type="submit" class="btn-predict"><i data-lucide="cpu"></i> Predict Severity</button>';

        form.innerHTML = html;
        if (typeof lucide !== 'undefined') lucide.createIcons();

        // Submit handler
        form.addEventListener('submit', handleSubmit);
    }

    async function handleSubmit(e) {
        e.preventDefault();
        const form = e.target;
        const btn = form.querySelector('.btn-predict');
        const resultsPanel = document.getElementById('predict-results');

        // Gather values
        const data = {};
        const fd = new FormData(form);
        fd.forEach((val, key) => {
            if (key === 'Date' || key === 'Time_of_Accident') {
                data[key] = val;
            } else if (key === 'Accident_Location_A_Chainage_km') {
                data[key] = parseFloat(val);
            } else if (val === '') {
                data[key] = null;
            } else {
                data[key] = parseInt(val, 10);
            }
        });

        // Loading state
        if (btn) { btn.disabled = true; btn.innerHTML = '<i data-lucide="loader" class="spin"></i> Predicting...'; }
        if (typeof lucide !== 'undefined') lucide.createIcons();

        try {
            const result = await API.predictSeverity(data);
            showResults(result);
        } catch (err) {
            if (resultsPanel) {
                resultsPanel.classList.remove('hidden');
                resultsPanel.innerHTML = '<div class="predict-error"><i data-lucide="alert-circle"></i><p>Prediction failed: ' + err.message + '</p><p>Please check that the backend is running and try again.</p></div>';
                if (typeof lucide !== 'undefined') lucide.createIcons();
            }
        } finally {
            if (btn) { btn.disabled = false; btn.innerHTML = '<i data-lucide="cpu"></i> Predict Severity'; }
            if (typeof lucide !== 'undefined') lucide.createIcons();
        }
    }

    function showResults(result) {
        const panel = document.getElementById('predict-results');
        if (!panel) return;
        panel.classList.remove('hidden');

        const sev = result.predicted_severity;
        const colorMap = CONFIG.SEVERITY_COLORS;
        const color = colorMap[sev] || '#94A3B8';

        let html = '<div class="severity-result">';
        html += '<span class="severity-badge" style="background:' + color + ';color:#fff">' + sev + '</span>';
        html += '<p class="model-version">Model v' + (result.model_version || CONFIG.VERSION) + '</p>';
        html += '</div>';
        html += '<div class="chart-container"><canvas id="prob-chart"></canvas></div>';
        html += '<div class="model-disclaimer"><i data-lucide="info"></i> This model classifies the likely severity of a reported accident based on road conditions, weather, and vehicle type. It does not predict when or where accidents will occur. Accuracy is limited by training data quality.</div>';

        panel.innerHTML = html;
        if (typeof lucide !== 'undefined') lucide.createIcons();

        // Draw probability chart
        if (probChart) { probChart.destroy(); probChart = null; }
        const ctx = document.getElementById('prob-chart');
        if (!ctx) return;

        const labels = Object.keys(result.probabilities);
        const values = Object.values(result.probabilities).map(v => (v * 100).toFixed(1));
        const colors = labels.map(l => colorMap[l] || '#94A3B8');

        probChart = new Chart(ctx, {
            type: 'bar',
            data: {
                labels: labels,
                datasets: [{
                    label: 'Probability (%)',
                    data: values,
                    backgroundColor: colors,
                    borderRadius: 6,
                    barThickness: 36
                }]
            },
            options: {
                indexAxis: 'y',
                responsive: true,
                maintainAspectRatio: false,
                plugins: {
                    legend: { display: false },
                    tooltip: { callbacks: { label: ctx => ctx.parsed.x + '%' } }
                },
                scales: {
                    x: { max: 100, grid: { color: '#E2E8F0' }, ticks: { callback: v => v + '%' } },
                    y: { grid: { display: false } }
                }
            }
        });
    }

    // Initialize
    buildForm();
}
