document.addEventListener("DOMContentLoaded", () => {
  const fileInput = document.getElementById("csvFile");
  const dropZone = document.getElementById("dropZone");
  const selectedFile = document.getElementById("selectedFile");
  const uploadMessage = document.getElementById("uploadMessage");
  const previewPanel = document.getElementById("previewPanel");
  const resultsPanel = document.getElementById("resultsPanel");
  const runButton = document.getElementById("runBatch");

  // Update this route to match the batch endpoint implemented by your backend.
  const BATCH_API_URL = "/api/predictions/batch";
  const MAX_FILE_BYTES = 10 * 1024 * 1024;
  let records = [];
  let currentFileName = "";
  let returnedResults = [];

  function message(element, text, type = "") {
    element.textContent = text;
    element.className = `message ${type}`;
  }

  // CSV parser supports quoted fields, escaped quotes and commas inside quotes.
  function parseCSV(text) {
    const rows = [];
    let row = [], field = "", quoted = false;
    for (let i = 0; i < text.length; i++) {
      const ch = text[i];
      if (quoted) {
        if (ch === '"' && text[i + 1] === '"') { field += '"'; i++; }
        else if (ch === '"') quoted = false;
        else field += ch;
      } else {
        if (ch === '"') quoted = true;
        else if (ch === ",") { row.push(field); field = ""; }
        else if (ch === "\n") { row.push(field); rows.push(row); row = []; field = ""; }
        else if (ch !== "\r") field += ch;
      }
    }
    row.push(field);
    if (row.some(value => value.trim() !== "")) rows.push(row);
    if (quoted) throw new Error("The CSV contains an unclosed quotation mark.");
    if (rows.length < 2) throw new Error("The CSV must contain a header row and at least one data row.");

    const headers = rows[0].map(value => value.trim().replace(/^\uFEFF/, "").toLowerCase());
    const ingredientIndex = headers.indexOf("ingredients");
    const productIndex = headers.indexOf("product_name");
    if (ingredientIndex === -1) throw new Error('Required column "ingredients" was not found. Please use the CSV template.');

    const parsed = rows.slice(1).map((values, index) => ({
      row_number: index + 2,
      product_name: productIndex >= 0 ? (values[productIndex] || "").trim() : "",
      ingredients: (values[ingredientIndex] || "").trim()
    })).filter(record => record.product_name || record.ingredients);

    if (!parsed.length) throw new Error("No non-empty ingredient records were found.");
    const missing = parsed.filter(record => !record.ingredients).length;
    if (missing) throw new Error(`${missing} row(s) have an empty ingredients value. Fill these rows or remove them before uploading.`);
    return parsed;
  }

  function renderPreview() {
    const body = document.getElementById("previewBody");
    body.replaceChildren();
    records.slice(0, 8).forEach((record, index) => {
      const tr = document.createElement("tr");
      [String(index + 1), record.product_name || "—", record.ingredients].forEach(value => {
        const td = document.createElement("td");
        td.textContent = value;
        tr.appendChild(td);
      });
      body.appendChild(tr);
    });
    document.getElementById("recordCount").textContent = `${records.length} record${records.length === 1 ? "" : "s"}`;
    document.getElementById("previewNote").textContent = records.length > 8
      ? `Showing the first 8 of ${records.length} records. All valid records will be sent for prediction.`
      : `All ${records.length} records are shown above.`;
    document.getElementById("fileName").textContent = currentFileName;
    document.getElementById("fileMeta").textContent = `${records.length} valid ingredient records detected`;
    selectedFile.hidden = false;
    previewPanel.hidden = false;
    resultsPanel.hidden = true;
    runButton.disabled = false;
  }

  function clearSelection() {
    fileInput.value = "";
    records = [];
    currentFileName = "";
    returnedResults = [];
    selectedFile.hidden = true;
    previewPanel.hidden = true;
    resultsPanel.hidden = true;
    runButton.disabled = true;
    message(uploadMessage, "");
  }

  async function loadFile(file) {
    if (!file) return;
    clearSelection();
    if (!file.name.toLowerCase().endsWith(".csv")) {
      message(uploadMessage, "Please select a .csv file.", "error"); return;
    }
    if (file.size > MAX_FILE_BYTES) {
      message(uploadMessage, "The selected file is larger than 10 MB.", "error"); return;
    }
    if (file.size === 0) {
      message(uploadMessage, "The selected file is empty.", "error"); return;
    }
    try {
      const text = await file.text();
      records = parseCSV(text);
      currentFileName = file.name;
      renderPreview();
      message(uploadMessage, "CSV file validated successfully. Review the preview before running predictions.", "success");
    } catch (error) {
      records = [];
      message(uploadMessage, error.message, "error");
    }
  }

  fileInput.addEventListener("change", () => loadFile(fileInput.files[0]));
  ["dragenter", "dragover"].forEach(type => dropZone.addEventListener(type, event => {
    event.preventDefault(); dropZone.classList.add("dragover");
  }));
  ["dragleave", "drop"].forEach(type => dropZone.addEventListener(type, event => {
    event.preventDefault(); dropZone.classList.remove("dragover");
  }));
  dropZone.addEventListener("drop", event => loadFile(event.dataTransfer.files[0]));
  document.getElementById("removeFile").addEventListener("click", clearSelection);
  document.getElementById("changeFile").addEventListener("click", () => fileInput.click());

  document.getElementById("downloadTemplate").addEventListener("click", () => {
    const csv = 'product_name,ingredients\n"Sample fruit drink","Water, sugar, fruit juice concentrate, citric acid"\n';
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = "nutriguard_batch_template.csv";
    document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  });

  function normalizeResultRows(payload) {
    const rows = payload.results || payload.predictions || payload.data;
    if (!Array.isArray(rows)) throw new Error("The server response did not contain a results array.");
    return rows.map((item, index) => ({
      product: item.product_name || item.product || records[index]?.product_name || `Record ${index + 1}`,
      quality: item.quality ?? item.prediction ?? item.predicted_quality ?? item.label ?? "Unavailable",
      status: item.error ? "Failed" : (item.status || "Completed"),
      error: item.error || ""
    }));
  }

  document.getElementById("runBatch").addEventListener("click", async () => {
    if (!records.length) return;
    runButton.disabled = true;
    message(document.getElementById("predictionMessage"), "Submitting records to the prediction service...");
    try {
      const response = await fetch(BATCH_API_URL, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ file_name: currentFileName, records })
      });
      const payload = await response.json().catch(() => ({}));
      if (response.status === 401) { window.location.href = "/authentication/login.html"; return; }
      if (!response.ok) throw new Error(payload.message || payload.error || `Batch prediction failed (${response.status}).`);
      returnedResults = normalizeResultRows(payload);
      renderResults(returnedResults);
      message(document.getElementById("predictionMessage"), "Batch prediction completed.", "success");
      resultsPanel.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      console.error("Batch prediction error:", error);
      message(document.getElementById("predictionMessage"), error.message || "Unable to process this batch.", "error");
    } finally {
      runButton.disabled = false;
    }
  });

  function renderResults(rows) {
    const body = document.getElementById("resultsBody");
    body.replaceChildren();
    rows.forEach((result, index) => {
      const tr = document.createElement("tr");
      const values = [String(index + 1), result.product, String(result.quality)];
      values.forEach(value => { const td = document.createElement("td"); td.textContent = value; tr.appendChild(td); });
      const statusCell = document.createElement("td");
      const pill = document.createElement("span");
      pill.className = `status-pill ${result.status.toLowerCase() === "failed" ? "failed" : ""}`;
      pill.textContent = result.status;
      statusCell.appendChild(pill); tr.appendChild(statusCell); body.appendChild(tr);
    });
    const succeeded = rows.filter(row => row.status.toLowerCase() !== "failed").length;
    document.getElementById("processedCount").textContent = rows.length;
    document.getElementById("successCount").textContent = succeeded;
    document.getElementById("errorCount").textContent = rows.length - succeeded;
    resultsPanel.hidden = false;
  }

  document.getElementById("downloadResults").addEventListener("click", () => {
    if (!returnedResults.length) return;
    const quote = value => `"${String(value ?? "").replace(/"/g, '""')}"`;
    const csv = [["product_name", "predicted_quality", "status"], ...returnedResults.map(row => [row.product, row.quality, row.status])]
      .map(row => row.map(quote).join(",")).join("\r\n");
    const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url; link.download = "nutriguard_batch_prediction_results.csv";
    document.body.appendChild(link); link.click(); link.remove(); URL.revokeObjectURL(url);
  });

  document.getElementById("newBatch").addEventListener("click", () => {
    clearSelection();
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
});
