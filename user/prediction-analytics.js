/* NutriGuard Prediction Analytics — expects GET /api/predictions/analytics */
(() => {
    "use strict";
    const API = { me: "/api/auth/me", logout: "/api/auth/logout", analytics: "/api/predictions/analytics" };
    const $ = id => document.getElementById(id);

    function setUser(user) {
        const name = user?.fullname || user?.name || user?.full_name || user?.username || "User";
        $("headerUserName").textContent = name;
        $("dropdownUserName").textContent = name;
        $("dropdownUserEmail").textContent = user?.email || "Account";
        $("profileAvatar").textContent = name.trim().charAt(0).toUpperCase() || "U";
    }
    async function loadUser() {
        try {
            const response = await fetch(API.me, { credentials:"include" });
            if (!response.ok) return;
            const payload = await response.json();
            setUser(payload.user || payload.data || payload);
        } catch (error) { console.warn("Could not load account details:", error); }
    }
    function setupProfile() {
        const button = $("profileButton"), dropdown = $("profileDropdown");
        button.addEventListener("click", event => {
            event.stopPropagation();
            const open = dropdown.classList.toggle("show");
            button.setAttribute("aria-expanded", String(open));
        });
        document.addEventListener("click", event => {
            if (!event.target.closest(".profile-wrapper")) {
                dropdown.classList.remove("show"); button.setAttribute("aria-expanded","false");
            }
        });
        $("logoutButton").addEventListener("click", async () => {
            try {
                const response = await fetch(API.logout,{method:"POST",credentials:"include"});
                if (response.ok) window.location.href="../index.html";
                else feedback("Unable to log out. Please try again.");
            } catch { feedback("Unable to connect to the server to log out."); }
        });
    }
    function feedback(message, error=true) {
        $("analyticsFeedback").textContent = message || "";
        $("analyticsFeedback").style.color = error ? "#b8782f" : "var(--green)";
    }
    function num(value) {
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed : 0;
    }
    function pick(data, keys, fallback=0) {
        for (const key of keys) if (data[key] !== undefined && data[key] !== null) return data[key];
        return fallback;
    }
    function renderBars(items) {
        const chart = $("trendChart");
        if (!Array.isArray(items) || !items.length) {
            chart.innerHTML = '<div class="chart-empty">No activity data is available for this period.</div>';
            return;
        }
        const max = Math.max(1, ...items.map(item => num(item.count ?? item.total ?? item.predictions)));
        chart.innerHTML = items.slice(-14).map(item => {
            const value = num(item.count ?? item.total ?? item.predictions);
            const label = String(item.label ?? item.date ?? item.period ?? "");
            const height = Math.max(2, value / max * 100);
            return `<div class="trend-column" title="${escapeHtml(label)}: ${value}">
                <span class="trend-value">${value}</span>
                <div class="trend-bar" style="height:${height}%"></div>
                <span class="trend-label">${escapeHtml(shortLabel(label))}</span>
            </div>`;
        }).join("");
    }
    function shortLabel(label) {
        const date = new Date(label);
        if (!Number.isNaN(date.getTime()) && /\\d/.test(label))
            return date.toLocaleDateString(undefined,{month:"short",day:"numeric"});
        return label.length > 9 ? label.slice(0,8) + "…" : label;
    }
    function renderDistribution(data) {
        const safe = num(pick(data,["safe","safe_count","safe_predictions"]));
        const unsafe = num(pick(data,["unsafe","unsafe_count","unsafe_predictions"]));
        const review = num(pick(data,["review","needs_review","review_count","uncertain"]));
        const total = safe + unsafe + review;
        $("distSafe").textContent = safe;
        $("distUnsafe").textContent = unsafe;
        $("distReview").textContent = review;
        const donut = $("distributionChart").querySelector(".donut-placeholder");
        if (!total) {
            donut.style.background = "conic-gradient(#e8f0e9 0 100%)";
            donut.querySelector("span").textContent = "0";
            return;
        }
        const safeEnd = safe / total * 100;
        const unsafeEnd = safeEnd + unsafe / total * 100;
        donut.style.background = `conic-gradient(#399365 0 ${safeEnd}%, #d66c5c ${safeEnd}% ${unsafeEnd}%, #d9a04e ${unsafeEnd}% 100%)`;
        donut.querySelector("span").textContent = total;
    }
    function renderTypes(single, batch) {
        const total = single + batch;
        const container = $("typeComparison");
        if (!total) {
            container.innerHTML = '<div class="comparison-empty">No prediction type data is available for this period.</div>';
            return;
        }
        const row = (label,value,kind) => `<div class="comparison-row ${kind}">
            <span class="comparison-label">${label}</span>
            <div class="comparison-track"><div class="comparison-fill" style="width:${value / total * 100}%"></div></div>
            <span class="comparison-value">${value}</span>
        </div>`;
        container.innerHTML = row("Single",single,"single") + row("Batch",batch,"batch");
    }
    function render(data) {
        const summary = data.summary || data.metrics || data;
        const total = num(pick(summary,["total","total_predictions","prediction_count"]));
        const single = num(pick(summary,["single","single_predictions","single_count"]));
        const batch = num(pick(summary,["batch","batch_predictions","batch_count"]));
        const safe = num(pick(summary,["safe","safe_predictions","safe_count"]));
        $("metricTotal").textContent = total;
        $("metricSingle").textContent = single;
        $("metricBatch").textContent = batch;
        $("metricSafe").textContent = safe;
        renderBars(data.activity || data.trend || data.predictions_over_time || []);
        renderDistribution(data.distribution || data.results || summary);
        renderTypes(single,batch);
    }
    function escapeHtml(value) {
        return String(value).replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
    }
    async function loadAnalytics() {
        const period = $("periodFilter").value;
        feedback("");
        ["metricTotal","metricSingle","metricBatch","metricSafe"].forEach(id => $(id).textContent = "…");
        try {
            const url = new URL(API.analytics, window.location.origin);
            if (period !== "all") url.searchParams.set("days",period);
            const response = await fetch(url.pathname + url.search,{credentials:"include",headers:{"Accept":"application/json"}});
            if (response.status === 401) throw new Error("Please sign in again to view your analytics.");
            if (!response.ok) throw new Error(`Analytics request failed (${response.status}).`);
            const payload = await response.json();
            const data = payload.analytics || payload.data || payload;
            render(data);
            feedback("",false);
        } catch (error) {
            ["metricTotal","metricSingle","metricBatch","metricSafe"].forEach(id => $(id).textContent = "—");
            $("trendChart").innerHTML = '<div class="chart-empty">Analytics could not be loaded.</div>';
            feedback(`${error.message} Check that GET ${API.analytics} is implemented in your backend.`);
        }
    }
    document.addEventListener("DOMContentLoaded", () => {
        setupProfile(); loadUser(); $("periodFilter").addEventListener("change",loadAnalytics); loadAnalytics();
    });
})();