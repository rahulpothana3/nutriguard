/* NutriGuard Prediction History
   Uses the original dashboard profile controls and the history API contract below. */
(() => {
    "use strict";

    const API = {
        me: "/api/auth/me",
        logout: "/api/auth/logout",
        history: "/api/predictions/history"
    };

    const $ = (id) => document.getElementById(id);
    const state = { records: [], filtered: [], page: 1, pageSize: 8 };

    function setUser(user) {
        const name = user?.fullname || user?.name || user?.full_name || user?.username || "User";
        const email = user?.email || "";
        $("headerUserName").textContent = name;
        $("dropdownUserName").textContent = name;
        $("dropdownUserEmail").textContent = email || "Account";
        $("profileAvatar").textContent = name.trim().charAt(0).toUpperCase() || "U";
    }

    async function loadUser() {
        try {
            const response = await fetch(API.me, { credentials: "include" });
            if (response.status === 401) return;
            if (!response.ok) return;
            const payload = await response.json();
            setUser(payload.user || payload.data || payload);
        } catch (error) {
            console.warn("Could not load account details:", error);
        }
    }

    function setupProfileMenu() {
        const button = $("profileButton");
        const dropdown = $("profileDropdown");
        button?.addEventListener("click", (event) => {
            event.stopPropagation();
            const isOpen = dropdown.classList.toggle("show");
            button.setAttribute("aria-expanded", String(isOpen));
        });
        document.addEventListener("click", (event) => {
            if (!event.target.closest(".profile-wrapper")) {
                dropdown?.classList.remove("show");
                button?.setAttribute("aria-expanded", "false");
            }
        });
        $("logoutButton")?.addEventListener("click", async () => {
            try {
                const response = await fetch(API.logout, {
                    method: "POST", credentials: "include"
                });
                if (response.ok) window.location.href = "../index.html";
                else showFeedback("Unable to log out. Please try again.");
            } catch {
                showFeedback("Unable to connect to the server to log out.");
            }
        });
    }

    function normalizeRecord(record, index) {
        const quality = String(record.quality ?? record.prediction ?? record.predicted_quality ??
            record.predicted_label ?? record.label ?? record.status ?? "Needs review").toLowerCase();
        let status = "review";
        if (/\bsafe\b/.test(quality) && !/unsafe/.test(quality)) status = "safe";
        else if (/unsafe|high.?risk|poor|reject/.test(quality)) status = "unsafe";

        const created = record.created_at || record.timestamp || record.date || record.predicted_at || "";
        const date = created ? new Date(created) : null;
        return {
            id: record.id ?? record.prediction_id ?? record.record_id ?? index,
            name: record.product_name || record.product || record.name || `Prediction ${index + 1}`,
            type: String(record.type || record.prediction_type || record.source || "single").toLowerCase().includes("batch") ? "batch" : "single",
            status,
            label: record.quality || record.prediction || record.predicted_quality || record.predicted_label || record.label || "Needs review",
            confidence: record.confidence ?? record.confidence_score ?? record.score ?? null,
            date: date && !Number.isNaN(date.getTime()) ? date : null,
            ingredients: record.ingredients || record.ingredient_text || record.input_text || "",
            model: record.model || record.model_name || "—",
            raw: record
        };
    }

    function formatDate(date) {
        return date ? date.toLocaleString(undefined, { year: "numeric", month: "short", day: "numeric" }) : "—";
    }

    function formatConfidence(value) {
        if (value === null || value === undefined || value === "") return "—";
        const number = Number(value);
        if (!Number.isFinite(number)) return String(value);
        return `${Math.round(number <= 1 ? number * 100 : number)}%`;
    }

    function showFeedback(message, isError = true) {
        const node = $("historyFeedback");
        node.textContent = message || "";
        node.style.color = isError ? "#b8782f" : "var(--green)";
    }

    function updateStats(records) {
        $("totalCount").textContent = records.length;
        $("safeCount").textContent = records.filter(r => r.status === "safe").length;
        $("reviewCount").textContent = records.filter(r => r.status !== "safe").length;
    }

    function getFilteredRecords() {
        const query = $("historySearch").value.trim().toLowerCase();
        const type = $("typeFilter").value;
        const status = $("statusFilter").value;
        const days = $("dateFilter").value;
        const cutoff = days === "all" ? null : new Date(Date.now() - Number(days) * 86400000);

        state.filtered = state.records.filter(record => {
            const matchesQuery = !query || `${record.name} ${record.ingredients}`.toLowerCase().includes(query);
            const matchesType = type === "all" || record.type === type;
            const matchesStatus = status === "all" || record.status === status;
            const matchesDate = !cutoff || (record.date && record.date >= cutoff);
            return matchesQuery && matchesType && matchesStatus && matchesDate;
        });
        state.page = 1;
        renderTable();
    }

    function renderTable() {
        const body = $("historyTableBody");
        const total = state.filtered.length;
        const pages = Math.max(1, Math.ceil(total / state.pageSize));
        state.page = Math.min(state.page, pages);
        const start = (state.page - 1) * state.pageSize;
        const visible = state.filtered.slice(start, start + state.pageSize);

        if (!visible.length) {
            body.innerHTML = `<tr><td colspan="6" class="table-message">No prediction records match your filters.</td></tr>`;
        } else {
            body.innerHTML = visible.map((record, offset) => {
                const index = start + offset;
                const safeName = escapeHtml(record.name);
                return `<tr>
                    <td><span class="table-record-name">${safeName}</span><span class="table-record-sub">ID: ${escapeHtml(String(record.id))}</span></td>
                    <td><span class="history-type">${escapeHtml(record.type)}</span></td>
                    <td><span class="result-pill ${record.status}">${escapeHtml(String(record.label))}</span></td>
                    <td>${escapeHtml(formatConfidence(record.confidence))}</td>
                    <td>${escapeHtml(formatDate(record.date))}</td>
                    <td><button class="view-detail-button" type="button" data-record-index="${index}">View details</button></td>
                </tr>`;
            }).join("");
        }

        $("historyResultCount").textContent = total
            ? `Showing ${start + 1}–${Math.min(start + state.pageSize, total)} of ${total} records`
            : "Showing 0 records";
        renderPagination(pages);
    }

    function renderPagination(pages) {
        const holder = $("historyPagination");
        holder.innerHTML = "";
        const addButton = (label, page, disabled = false, active = false) => {
            const button = document.createElement("button");
            button.type = "button";
            button.className = `page-button${active ? " active" : ""}`;
            button.textContent = label;
            button.disabled = disabled;
            button.addEventListener("click", () => { state.page = page; renderTable(); });
            holder.appendChild(button);
        };
        addButton("‹", state.page - 1, state.page === 1);
        for (let page = 1; page <= pages; page++) addButton(String(page), page, false, page === state.page);
        addButton("›", state.page + 1, state.page === pages);
    }

    function escapeHtml(value) {
        return String(value).replace(/[&<>"']/g, char => ({
            "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
        })[char]);
    }

    function openDetails(index) {
        const record = state.filtered[index];
        if (!record) return;
        const body = $("predictionModalBody");
        body.innerHTML = `<div class="detail-grid">
            <div class="detail-item"><small>Product / Record</small><strong>${escapeHtml(record.name)}</strong></div>
            <div class="detail-item"><small>Prediction type</small><strong>${escapeHtml(record.type)}</strong></div>
            <div class="detail-item"><small>Result</small><strong>${escapeHtml(String(record.label))}</strong></div>
            <div class="detail-item"><small>Confidence</small><strong>${escapeHtml(formatConfidence(record.confidence))}</strong></div>
            <div class="detail-item"><small>Date</small><strong>${escapeHtml(record.date ? record.date.toLocaleString() : "—")}</strong></div>
            <div class="detail-item"><small>Model</small><strong>${escapeHtml(record.model)}</strong></div>
            <div class="detail-item detail-full"><small>Ingredients / Input text</small><div class="detail-ingredients">${escapeHtml(record.ingredients || "No ingredient text was included in this history response.")}</div></div>
        </div>`;
        $("predictionModal").classList.add("show");
        $("predictionModal").setAttribute("aria-hidden", "false");
    }

    function closeDetails() {
        $("predictionModal").classList.remove("show");
        $("predictionModal").setAttribute("aria-hidden", "true");
    }

    async function loadHistory() {
        const button = $("refreshHistory");
        button.disabled = true;
        button.textContent = "↻ Loading...";
        showFeedback("");
        $("historyTableBody").innerHTML = `<tr><td colspan="6" class="table-message">Loading prediction history...</td></tr>`;
        try {
            const response = await fetch(API.history, {
                method: "GET", credentials: "include",
                headers: { "Accept": "application/json" }
            });
            if (response.status === 401) {
                $("historyTableBody").innerHTML = `<tr><td colspan="6" class="table-message">Please sign in to view your prediction history.</td></tr>`;
                showFeedback("Your session may have expired. Please sign in again.");
                return;
            }
            if (!response.ok) throw new Error(`History request failed (${response.status}).`);
            const payload = await response.json();
            const rows = Array.isArray(payload) ? payload :
                (payload.records || payload.history || payload.predictions || payload.data || []);
            if (!Array.isArray(rows)) throw new Error("The history API did not return a records array.");
            state.records = rows.map(normalizeRecord);
            updateStats(state.records);
            getFilteredRecords();
            if (!state.records.length) showFeedback("No saved predictions were returned by the server.", false);
        } catch (error) {
            $("totalCount").textContent = "—";
            $("safeCount").textContent = "—";
            $("reviewCount").textContent = "—";
            $("historyTableBody").innerHTML = `<tr><td colspan="6" class="table-message">Prediction history could not be loaded.</td></tr>`;
            showFeedback(`${error.message} Check that GET ${API.history} exists in your backend.`);
        } finally {
            button.disabled = false;
            button.textContent = "↻ Refresh History";
        }
    }

    function init() {
        setupProfileMenu();
        loadUser();
        $("historySearch").addEventListener("input", getFilteredRecords);
        ["typeFilter", "statusFilter", "dateFilter"].forEach(id =>
            $(id).addEventListener("change", getFilteredRecords));
        $("clearFilters").addEventListener("click", () => {
            $("historySearch").value = "";
            $("typeFilter").value = "all";
            $("statusFilter").value = "all";
            $("dateFilter").value = "all";
            getFilteredRecords();
        });
        $("refreshHistory").addEventListener("click", loadHistory);
        $("historyTableBody").addEventListener("click", event => {
            const button = event.target.closest("[data-record-index]");
            if (button) openDetails(Number(button.dataset.recordIndex));
        });
        $("closePredictionModal").addEventListener("click", closeDetails);
        $("predictionModal").addEventListener("click", event => {
            if (event.target.hasAttribute("data-close-modal")) closeDetails();
        });
        document.addEventListener("keydown", event => { if (event.key === "Escape") closeDetails(); });
        loadHistory();
    }

    document.addEventListener("DOMContentLoaded", init);
})();