// RoadGuard Live — Main Initialization
(function () {
    'use strict';

    /* ---- Navbar scroll shadow ---- */
    const navbar = document.querySelector('.navbar');
    function handleScroll() {
        if (!navbar) return;
        navbar.classList.toggle('scrolled', window.scrollY > 50);
        // back-to-top
        const btn = document.querySelector('.back-to-top');
        if (btn) btn.classList.toggle('visible', window.scrollY > 500);
    }
    window.addEventListener('scroll', handleScroll, { passive: true });

    /* ---- Active nav link tracking ---- */
    function setupNavTracking() {
        const sections = document.querySelectorAll('main section[id]');
        const links = document.querySelectorAll('.nav-links a[href^="#"]');
        const obs = new IntersectionObserver(entries => {
            entries.forEach(e => {
                if (e.isIntersecting) {
                    links.forEach(l => l.classList.remove('active'));
                    const active = document.querySelector('.nav-links a[href="#' + e.target.id + '"]');
                    if (active) active.classList.add('active');
                }
            });
        }, { rootMargin: '-80px 0px -60% 0px', threshold: 0 });
        sections.forEach(s => obs.observe(s));
    }

    /* ---- Mobile menu ---- */
    function setupMobileMenu() {
        const toggle = document.querySelector('.mobile-menu-btn');
        const nav = document.querySelector('.nav-links');
        if (!toggle || !nav) return;
        toggle.addEventListener('click', () => {
            nav.classList.toggle('active');
            toggle.setAttribute('aria-expanded', nav.classList.contains('active'));
        });
        nav.querySelectorAll('a').forEach(a => a.addEventListener('click', () => {
            nav.classList.remove('active');
            toggle.setAttribute('aria-expanded', 'false');
        }));
        document.addEventListener('click', e => {
            if (!nav.contains(e.target) && !toggle.contains(e.target)) {
                nav.classList.remove('active');
                toggle.setAttribute('aria-expanded', 'false');
            }
        });
    }

    /* ---- Smooth scroll ---- */
    function setupSmoothScroll() {
        document.querySelectorAll('a[href^="#"]').forEach(a => {
            a.addEventListener('click', e => {
                e.preventDefault();
                const id = a.getAttribute('href').slice(1);
                const el = document.getElementById(id);
                if (el) {
                    const top = el.getBoundingClientRect().top + window.scrollY - 80;
                    window.scrollTo({ top, behavior: 'smooth' });
                }
            });
        });
    }

    /* ---- Typewriter ---- */
    function setupTypewriter() {
        const el = document.getElementById('typewriter');
        if (!el) return;
        const words = ['Predict Severity.', 'Save Lives.', 'Analyze Trends.', 'Prevent Accidents.'];
        let wi = 0, ci = 0, deleting = false;

        function tick() {
            const word = words[wi];
            if (!deleting) {
                el.textContent = word.slice(0, ++ci);
                if (ci === word.length) { deleting = true; setTimeout(tick, 2000); return; }
                setTimeout(tick, 100);
            } else {
                el.textContent = word.slice(0, --ci);
                if (ci === 0) { deleting = false; wi = (wi + 1) % words.length; setTimeout(tick, 500); return; }
                setTimeout(tick, 50);
            }
        }
        tick();
    }

    /* ---- Fade-in on scroll ---- */
    function setupFadeIn() {
        const obs = new IntersectionObserver(entries => {
            entries.forEach(e => { if (e.isIntersecting) { e.target.classList.add('visible'); obs.unobserve(e.target); } });
        }, { threshold: 0.1 });
        document.querySelectorAll('.fade-in').forEach(el => obs.observe(el));
    }

    /* ---- Back to top ---- */
    function setupBackToTop() {
        const btn = document.querySelector('.back-to-top');
        if (btn) btn.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
    }

    /* ---- Contact form ---- */
    function setupContactForm() {
        const form = document.getElementById('contact-form');
        if (!form) return;
        form.addEventListener('submit', async e => {
            e.preventDefault();
            const name = form.querySelector('[name="name"]').value.trim();
            const email = form.querySelector('[name="email"]').value.trim();
            const message = form.querySelector('[name="message"]').value.trim();
            const successEl = form.querySelector('.success-message');
            const errorEl = form.querySelector('.error-message');
            if (successEl) successEl.style.display = 'none';
            if (errorEl) errorEl.style.display = 'none';

            if (!name || !email || !email.includes('@') || !message) {
                if (errorEl) { errorEl.textContent = 'Please fill all fields with a valid email.'; errorEl.style.display = 'block'; }
                return;
            }
            try {
                await API.submitContact({ name, email, message });
                if (successEl) { successEl.textContent = 'Thank you! Your message has been sent.'; successEl.style.display = 'block'; }
                form.reset();
            } catch (err) {
                // localStorage fallback
                const saved = JSON.parse(localStorage.getItem('rg_contact') || '[]');
                saved.push({ name, email, message, ts: new Date().toISOString() });
                localStorage.setItem('rg_contact', JSON.stringify(saved));
                if (successEl) { successEl.textContent = 'Message saved locally. It will be sent when the server is available.'; successEl.style.display = 'block'; }
            }
        });
    }

    /* ---- Health check ---- */
    async function healthCheck() {
        try {
            const h = await API.getHealth();
            if (!h.model_loaded) {
                const banner = document.createElement('div');
                banner.className = 'health-banner';
                banner.innerHTML = '<i data-lucide="alert-triangle"></i> ML model not loaded. Predictions may be unavailable.';
                document.body.prepend(banner);
                if (typeof lucide !== 'undefined') lucide.createIcons();
            }
        } catch (_) { /* server not running yet — dashboard will show fallback */ }
    }

    /* ---- Init ---- */
    document.addEventListener('DOMContentLoaded', () => {
        setupNavTracking();
        setupMobileMenu();
        setupSmoothScroll();
        setupTypewriter();
        setupFadeIn();
        setupBackToTop();
        setupContactForm();
        healthCheck();

        if (typeof lucide !== 'undefined') lucide.createIcons();
        if (typeof initDashboard === 'function') initDashboard();
        if (typeof initPredict === 'function') initPredict();
        if (typeof initAnalytics === 'function') initAnalytics();
    });
})();
