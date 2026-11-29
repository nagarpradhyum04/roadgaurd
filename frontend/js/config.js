// RoadGuard Live — Configuration
const CONFIG = {
    API_BASE: window.location.origin,
    ENDPOINTS: {
        health: '/health',
        predict: '/api/v1/predict/severity',
        incidents: '/api/v1/incidents',
        stats: '/api/v1/stats',
        options: '/api/v1/meta/options',
        inputFields: '/api/v1/meta/input-fields',
        sensorData: '/api/v1/sensor-data',
        sensorLatest: '/api/v1/sensor-data/latest',
        riskLive: '/api/v1/risk/live',
        alerts: '/api/v1/alerts',
        analytics: '/api/v1/analytics/summary',
        contact: '/api/v1/contact'
    },
    REFRESH_INTERVAL: 10000,
    MAP: {
        center: [20.5937, 78.9629],
        zoom: 5,
        tileUrl: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
        attribution: '&copy; OpenStreetMap contributors'
    },
    SEVERITY_COLORS: {
        'Fatal': '#EF4444',
        'Grievous Injury': '#F59E0B',
        'Minor Injury': '#3B82F6',
        'No Injury': '#10B981'
    },
    CHART_COLORS: ['#0E7490', '#F59E0B', '#EF4444', '#10B981', '#3B82F6', '#8B5CF6', '#EC4899'],
    VERSION: '1.0.0'
};
