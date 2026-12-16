document.addEventListener("DOMContentLoaded", function () {
    let currentRows = [];
    const tbody = document.getElementById("datasetPreviewBody");
    const searchInput = document.getElementById("datasetSearchInput");
    const csvInput = document.getElementById("csvDatasetInput");
    const loadCsvBtn = document.getElementById("loadCsvBtn");
    const resetBtn = document.getElementById("resetSampleCsvBtn");
    const statusMsg = document.getElementById("csvStatusMsg");

    function badgeClass(q) {
        const s = String(q).toLowerCase();
        if (s.includes("high") || s.includes("a")) return "safe";
        if (s.includes("medium") || s.includes("b")) return "moderate";
        return "high";
    }

    function applyOverview(data) {
        if (!data) return;
        document.getElementById("dsTotalRows").textContent = Number(data.total_rows || 0).toLocaleString();
        document.getElementById("dsColCount").textContent = String(data.col_count || 0);
        document.getElementById("dsMissingCount").textContent = Number(data.missing_cells || 0).toLocaleString();
        document.getElementById("dsDupCount").textContent = Number(data.duplicate_rows || 0).toLocaleString();
        document.getElementById("activeDatasetBadge").textContent = `Active: ${data.dataset_name || "dataset.csv"}`;

        const cc = data.class_counts || {};
        const total = Math.max(1, Number(data.total_rows || 1));
        const high = Number(cc.High || 0);
        const med = Number(cc.Medium || 0);
        const low = Number(cc.Low || 0);

        document.getElementById("gradeACount").textContent = `${high.toLocaleString()} (${((high / total) * 100).toFixed(1)}%)`;
        document.getElementById("gradeBCount").textContent = `${med.toLocaleString()} (${((med / total) * 100).toFixed(1)}%)`;
        document.getElementById("gradeCCount").textContent = `${low.toLocaleString()} (${((low / total) * 100).toFixed(1)}%)`;

        currentRows = Array.isArray(data.rows) ? data.rows : [];
        renderRows(currentRows);
    }

    function renderRows(rows) {
        if (!rows.length) {
            tbody.innerHTML = `<tr><td colspan="5" style="text-align:center;color:var(--muted);">No matching records found.</td></tr>`;
            return;
        }
        tbody.innerHTML = rows.map(r => `
            <tr>
                <td><strong>${r.id}</strong></td>
                <td>${r.name}</td>
                <td class="ingredient-cell">${r.text}</td>
                <td>${r.allergen}</td>
                <td><span class="pill ${badgeClass(r.quality)}">${r.quality}</span></td>
            </tr>
        `).join("");
    }

    async function fetchOverview() {
        try {
            const res = await fetch("/api/admin/dataset/overview", { credentials: "same-origin" });
            const jsonData = await res.json();
            if (res.ok && jsonData.success) applyOverview(jsonData.data);
        } catch (e) {
            console.error("Dataset overview fetch error:", e);
        }
    }

    searchInput.addEventListener("input", function () {
        const q = searchInput.value.trim().toLowerCase();
        const filtered = currentRows.filter(r =>
            String(r.name).toLowerCase().includes(q) ||
            String(r.text).toLowerCase().includes(q) ||
            String(r.id).toLowerCase().includes(q)
        );
        renderRows(filtered);
    });

    loadCsvBtn.addEventListener("click", async function () {
        const file = csvInput.files[0];
        if (!file) {
            statusMsg.style.color = "#b53030";
            statusMsg.textContent = "Please select a .csv file first.";
            return;
        }
        const formData = new FormData();
        formData.append("file", file);

        loadCsvBtn.disabled = true;
        loadCsvBtn.textContent = "Uploading...";
        try {
            const res = await fetch("/api/admin/dataset/upload", {
                method: "POST",
                credentials: "same-origin",
                body: formData
            });
            const jsonData = await res.json();
            if (!res.ok || !jsonData.success) throw new Error(jsonData.message || "Upload failed");
            applyOverview(jsonData.data);
            statusMsg.style.color = "var(--green)";
            statusMsg.textContent = `Uploaded and inspected ${file.name} (${jsonData.data.total_rows} rows).`;
        } catch (err) {
            statusMsg.style.color = "#b53030";
            statusMsg.textContent = err.message;
        } finally {
            loadCsvBtn.disabled = false;
            loadCsvBtn.textContent = "Load & Inspect CSV";
        }
    });

    resetBtn.addEventListener("click", function () {
        csvInput.value = "";
        statusMsg.textContent = "";
        fetchOverview();
    });

    fetchOverview();
});
