document.addEventListener("DOMContentLoaded", function () {
    let comparisons = [];
    const selectEl = document.getElementById("sampleRecordSelect");
    const beforeRawEl = document.getElementById("beforeRawText");
    const beforeIssuesEl = document.getElementById("beforeIssuesText");
    const afterCleanEl = document.getElementById("afterCleanText");
    const afterTokensEl = document.getElementById("afterTokensWrap");
    const runBtn = document.getElementById("runPreprocessingBtn");
    const statusPill = document.getElementById("prepStatusPill");
    const statsBody = document.getElementById("prepStatsBody");

    function renderComparison(index) {
        if (!comparisons.length) return;
        const s = comparisons[index] || comparisons[0];
        beforeRawEl.textContent = s.raw || "";
        beforeIssuesEl.textContent = "Raw casing, punctuation and stop-words";
        afterCleanEl.textContent = s.clean || "";
        const toks = Array.isArray(s.tokens) ? s.tokens : [];
        afterTokensEl.replaceChildren(...toks.map(t => { const chip = document.createElement("span"); chip.className = "token-chip"; chip.textContent = t; return chip; }));
    }

    function applyStats(st) {
        if (!st) return;
        statsBody.innerHTML = `
            <tr>
                <td><strong>Total Dataset Records</strong></td>
                <td>${Number(st.raw_rows || 0).toLocaleString()} rows</td>
                <td><strong>${Number(st.clean_rows || 0).toLocaleString()} rows</strong></td>
                <td><span class="pill blue">${Number(st.clean_rows || 0) - Number(st.raw_rows || 0)} rows delta</span></td>
            </tr>
            <tr>
                <td><strong>Missing / Null Entries</strong></td>
                <td>${Number(st.missing_before || 0).toLocaleString()} missing cells</td>
                <td><strong>${Number(st.missing_after || 0)} missing cells</strong></td>
                <td><span class="pill safe">Measured</span></td>
            </tr>
            <tr>
                <td><strong>Duplicate Records</strong></td>
                <td>${Number(st.dups_before || 0).toLocaleString()} duplicates</td>
                <td><strong>${Number(st.dups_after || 0)} duplicates</strong></td>
                <td><span class="pill safe">Measured</span></td>
            </tr>
            <tr>
                <td><strong>Vocabulary / Unique Tokens</strong></td>
                <td>${Number(st.raw_vocab || 0).toLocaleString()} raw tokens</td>
                <td><strong>${Number(st.clean_vocab || 0).toLocaleString()} processed tokens</strong></td>
                <td><span class="pill orange">Normalized</span></td>
            </tr>
            <tr>
                <td><strong>Average Tokens per Record</strong></td>
                <td>${st.avg_raw_tokens ?? 0} tokens</td>
                <td><strong>${st.avg_clean_tokens ?? 0} clean tokens</strong></td>
                <td><span class="pill blue">Stop-words removed</span></td>
            </tr>
            <tr>
                <td><strong>Target Column (<code>quality</code>)</strong></td>
                <td>Raw labels</td>
                <td><strong>Encoded Classes: ${(Array.isArray(st.labels) ? st.labels : Object.keys(st.labels || {})).join(", ")}</strong></td>
                <td><span class="pill safe">ML Ready</span></td>
            </tr>
        `;
        comparisons = Array.isArray(st.comparisons) ? st.comparisons : [];
        selectEl.replaceChildren(...comparisons.map((c, idx) => new Option(`Record ${idx + 1}: ${String(c.raw || "").slice(0, 48)}...`, String(idx))));
        renderComparison(0);
    }

    async function runPreprocess(isInitial = false) {
        runBtn.disabled = true;
        runBtn.textContent = "Processing...";
        statusPill.textContent = "Running NLTK Pipeline...";
        statusPill.className = "pill warning";
        try {
            const res = await fetch("/api/admin/preprocess", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({})
            });
            const jsonData = await res.json();
            if (!res.ok || !jsonData.success) throw new Error(jsonData.message || "Preprocessing failed");
            applyStats(jsonData.data);
            statusPill.textContent = jsonData.data.lemmatization_available === false ? "Completed — WordNet unavailable" : "Completed & Saved";
            statusPill.className = "pill safe";
        } catch (err) {
            statusPill.textContent = err.message || "Preprocessing failed";
            statusPill.className = "pill danger";
            console.error(err);
        } finally {
            runBtn.disabled = false;
            runBtn.innerHTML = `Run Preprocessing Pipeline <span>→</span>`;
        }
    }

    selectEl.addEventListener("change", () => renderComparison(Number(selectEl.value)));
    runBtn.addEventListener("click", () => runPreprocess(false));
    statusPill.textContent = "Ready to run";
});
