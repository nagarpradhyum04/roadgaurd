// RoadGuard Live — API Client
const API = {
    async request(endpoint, options = {}) {
        const url = CONFIG.API_BASE + endpoint;
        const defaults = {
            headers: { 'Content-Type': 'application/json' },
        };
        const cfg = { ...defaults, ...options };
        const controller = new AbortController();
        const timeoutId = setTimeout(() => controller.abort(), 15000);

        try {
            const response = await fetch(url, { ...cfg, signal: controller.signal });
            clearTimeout(timeoutId);
            if (!response.ok) {
                const err = await response.json().catch(() => ({ detail: response.statusText }));
                throw new Error(err.detail || 'HTTP ' + response.status);
            }
            return await response.json();
        } catch (err) {
            clearTimeout(timeoutId);
            if (err.name === 'AbortError') throw new Error('Request timed out. Please check your connection and try again.');
            throw err;
        }
    },
    get(ep) { return this.request(ep, { method: 'GET' }); },
    post(ep, data) { return this.request(ep, { method: 'POST', body: JSON.stringify(data) }); },

    getHealth()        { return this.get(CONFIG.ENDPOINTS.health); },
    getOptions()       { return this.get(CONFIG.ENDPOINTS.options); },
    getInputFields()   { return this.get(CONFIG.ENDPOINTS.inputFields); },
    predictSeverity(d) { return this.post(CONFIG.ENDPOINTS.predict, d); },
    getIncidents(p)    { return this.get(CONFIG.ENDPOINTS.incidents + (p ? '?' + p : '')); },
    getStats()         { return this.get(CONFIG.ENDPOINTS.stats); },
    getSensorLatest()  { return this.get(CONFIG.ENDPOINTS.sensorLatest); },
    getRiskLive()      { return this.get(CONFIG.ENDPOINTS.riskLive); },
    getAlerts()        { return this.get(CONFIG.ENDPOINTS.alerts); },
    getAnalytics()     { return this.get(CONFIG.ENDPOINTS.analytics); },
    submitContact(d)   { return this.post(CONFIG.ENDPOINTS.contact, d); },
    postSensorData(d)  { return this.post(CONFIG.ENDPOINTS.sensorData, d); }
};
