document.addEventListener("DOMContentLoaded", function () {
    const selectEl = document.getElementById("evalModelSelect");
    const titleEl = document.getElementById("cmTitle");
    const gridEl = document.getElementById("confusionMatrixGrid");
    const tableBody = document.querySelector(".admin-table tbody");

    let evalData = null;

    function renderMetricsTable() {
        if (!evalData || !evalData.metrics) return;
        const m = evalData.metrics;
        const order = [
            ["CRLC", "Contextual Rule Learning Classifier (Proposed)"],
            ["DT", "Decision Tree"],
            ["KNN", "K-Nearest Neighbors"],
            ["GNB", "Gaussian Naive Bayes"]
        ];
        const available = order.filter(([key]) => Boolean(m[key]));
        const bestKey = available.reduce((best, current) =>
            !best || m[current[0]].accuracy > m[best].accuracy ? current[0] : best, null);
        tableBody.innerHTML = available.map(([key, label]) => {
            const item = m[key];
            const isBest = key === bestKey;
            return `<tr class="${isBest ? "best-model-row" : ""}">
                <td><strong>${label}</strong> ${isBest ? '<span class="recommended-tag">BEST</span>' : ""}</td>
                <td><strong>${item.accuracy}%</strong></td>
                <td>${item.precision}%</td>
                <td>${item.recall}%</td>
                <td><strong>${item.f1}%</strong></td>
                <td>${item.roc_auc ?? "—"}</td>
            </tr>`;
        }).join("");
    }

    function renderMatrix(key) {
        if (!evalData) return;
        const labels = evalData.labels || ["High", "Low", "Medium"];
        const cms = evalData.confusion_matrices || {};
        const cm = cms[key] || [[0,0,0],[0,0,0],[0,0,0]];
        const acc = evalData.metrics?.[key]?.accuracy ?? "";
        titleEl.textContent = `Confusion Matrix — ${key.toUpperCase()}${acc !== "" ? ` (${acc}%)` : ""}`;

        let html = `<div></div>` + labels.map(l => `<div class="cm-label">Pred ${l}</div>`).join("");
        cm.forEach((row, rIdx) => {
            html += `<div class="cm-label">Actual ${labels[rIdx] || rIdx}</div>`;
            row.forEach((val, cIdx) => {
                const cls = rIdx === cIdx ? "cm-cell cm-diag" : "cm-cell cm-off";
                html += `<div class="${cls}">${val}</div>`;
            });
        });
        gridEl.innerHTML = html;
    }

    async function loadEvaluation() {
        try {
            const res = await fetch("/api/admin/evaluate", { credentials: "same-origin" });
            const jsonData = await res.json();
            if (res.ok && jsonData.success) {
                evalData = jsonData.data;
                renderMetricsTable();
                renderMatrix(selectEl.value);
            }
        } catch (err) {
            console.error("Evaluation load error:", err);
        }
    }

    selectEl.addEventListener("change", () => renderMatrix(selectEl.value));
    loadEvaluation();
});
