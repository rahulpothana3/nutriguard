document.addEventListener("DOMContentLoaded", function () {
    const inputEl = document.getElementById("spanInputText");
    const extractBtn = document.getElementById("extractSpanBtn");
    const spansWrap = document.getElementById("detectedSpansWrap");
    const vectorBox = document.getElementById("vectorPreviewBox");
    const cachedEl = document.getElementById("cachedVectorCount");

    async function runPreview() {
        const text = inputEl.value.trim();
        if (!text) return;
        extractBtn.disabled = true;
        extractBtn.textContent = "Extracting...";
        try {
            const res = await fetch("/api/admin/features/preview", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ text })
            });
            const jsonData = await res.json();
            if (!res.ok || !jsonData.success) throw new Error(jsonData.message || "Extraction failed");
            const d = jsonData.data;

            spansWrap.innerHTML = (d.spans || []).map(sp => {
                const cls = sp.kind === "additive" ? "span-additive" : (sp.kind === "allergen" ? "span-allergen" : "span-entity");
                return `<span class="span-chip ${cls}">[${sp.tag}] ${sp.text}</span>`;
            }).join("");

            vectorBox.textContent =
`Encoder: ${d.model_name}
Vector Dimension: ${d.vector_dim}-D
Pooled Embedding Preview (first 12 dims):
[${(d.preview_values || []).slice(0, 6).join(", ")},
 ${(d.preview_values || []).slice(6, 12).join(", ")}]`;
        } catch (err) {
            vectorBox.textContent = "Error: " + err.message;
        } finally {
            extractBtn.disabled = false;
            extractBtn.innerHTML = `Extract SpanBERT Features <span>→</span>`;
        }
    }

    async function extractFullDataset() {
        try {
            const res = await fetch("/api/admin/features/extract", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({})
            });
            const jsonData = await res.json();
            if (res.ok && jsonData.success && cachedEl) {
                cachedEl.textContent = Number(jsonData.data.records_encoded || 0).toLocaleString();
            }
        } catch (err) {
            console.warn("Dataset feature cache error:", err);
        }
    }

    extractBtn.addEventListener("click", async () => {
        await runPreview();
        await extractFullDataset();
    });

    runPreview();
});
