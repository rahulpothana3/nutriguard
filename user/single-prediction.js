document.addEventListener("DOMContentLoaded", () => {
  const form = document.getElementById("predictionForm");
  const productInput = document.getElementById("productName");
  const ingredientsInput = document.getElementById("ingredients");
  const charCount = document.getElementById("charCount");
  const clearButton = document.getElementById("clearButton");
  const loadSampleButton = document.getElementById("loadSampleButton");
  const predictButton = document.getElementById("predictButton");
  const buttonText = document.getElementById("buttonText");
  const formMessage = document.getElementById("formMessage");
  const resultPanel = document.getElementById("resultPanel");

  // Change this URL if your Python backend uses a different route.
  const PREDICTION_API_URL = "/api/predictions/single";

  ingredientsInput.addEventListener("input", () => {
    charCount.textContent = `${ingredientsInput.value.length} / 5000`;
  });

  loadSampleButton.addEventListener("click", async () => {
    loadSampleButton.disabled = true;
    const originalLabel = loadSampleButton.textContent;
    loadSampleButton.textContent = "Loading sample...";
    try {
      // This is the same CSV shipped with the project and used by the milk model.
      const response = await fetch("/data/milk_dataset_for_trasnformer.csv", {
        credentials: "same-origin",
        cache: "no-store"
      });
      if (!response.ok) {
        throw new Error(`Could not load the milk dataset (HTTP ${response.status}).`);
      }

      const csv = await response.text();
      // Parse CSV records safely, including quoted commas and line breaks.
      const parseCSV = (source) => {
        const records = [];
        let record = [], field = "", quoted = false;
        for (let i = 0; i < source.length; i++) {
          const ch = source[i];
          if (ch === '"') {
            if (quoted && source[i + 1] === '"') { field += '"'; i++; }
            else quoted = !quoted;
          } else if (ch === "," && !quoted) {
            record.push(field); field = "";
          } else if ((ch === "\n" || ch === "\r") && !quoted) {
            if (ch === "\r" && source[i + 1] === "\n") i++;
            record.push(field);
            if (record.some(value => value.trim() !== "")) records.push(record);
            record = []; field = "";
          } else {
            field += ch;
          }
        }
        record.push(field);
        if (record.some(value => value.trim() !== "")) records.push(record);
        return records;
      };

      const rows = parseCSV(csv);
      if (rows.length < 2) throw new Error("The milk dataset file contains no data rows.");
      const headers = rows[0].map(value => value.replace(/^\uFEFF/, "").trim().toLowerCase());
      const descriptionIndex = headers.indexOf("description");
      const qualityIndex = headers.indexOf("quality");
      if (descriptionIndex < 0) throw new Error("The milk dataset is missing its description column.");

      // Pick the first complete data record, skipping blank or malformed rows.
      const record = rows.slice(1).find(row => row[descriptionIndex] && row[descriptionIndex].trim());
      if (!record) throw new Error("No usable sample description was found in the milk dataset.");

      const description = record[descriptionIndex].trim();
      const quality = qualityIndex >= 0 ? (record[qualityIndex] || "").trim() : "";
      ingredientsInput.value = description;
      productInput.value = `Milk dataset sample${quality ? ` (${quality})` : ""}`;
      ingredientsInput.dispatchEvent(new Event("input", { bubbles: true }));
      formMessage.textContent = "Sample data filled from the milk dataset. You can edit it or click Analyze Ingredients.";
      formMessage.className = "form-message success";
      resultPanel.hidden = true;
      ingredientsInput.focus();
    } catch (error) {
      showMessage(error.message || "Unable to load sample data.", "error");
    } finally {
      loadSampleButton.disabled = false;
      loadSampleButton.textContent = originalLabel;
    }
  });

  clearButton.addEventListener("click", () => {
    form.reset();
    charCount.textContent = "0 / 5000";
    formMessage.textContent = "";
    formMessage.className = "form-message";
    resultPanel.hidden = true;
    ingredientsInput.focus();
  });

  function showMessage(message, type) {
    formMessage.textContent = message;
    formMessage.className = `form-message ${type}`;
  }

  function getPredictionData(payload) {
    // Supports common response shapes while keeping the backend authoritative.
    const data = payload.result || payload.prediction_result || payload;
    return {
      quality: data.quality ?? data.prediction ?? data.predicted_quality ?? data.label,
      model: data.model ?? data.model_name,
      confidence: data.confidence ?? data.prediction_confidence,
      description: data.message ?? data.description
    };
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const ingredients = ingredientsInput.value.trim();
    const productName = productInput.value.trim();

    if (!ingredients) {
      showMessage("Please enter an ingredient description before analyzing.", "error");
      ingredientsInput.focus();
      return;
    }

    predictButton.disabled = true;
    clearButton.disabled = true;
    buttonText.textContent = "Analyzing...";
    showMessage("Submitting ingredient text for prediction...", "");
    resultPanel.hidden = true;

    try {
      const response = await fetch(PREDICTION_API_URL, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          product_name: productName,
          ingredients: ingredients
        })
      });

      const payload = await response.json().catch(() => ({}));

      if (response.status === 401) {
        window.location.href = "/authentication/login.html";
        return;
      }
      if (!response.ok) {
        throw new Error(payload.message || payload.error || `Prediction request failed (${response.status}).`);
      }

      const prediction = getPredictionData(payload);
      if (prediction.quality === undefined || prediction.quality === null || prediction.quality === "") {
        throw new Error("The server response did not contain a Quality prediction. Check the backend response format.");
      }

      document.getElementById("resultQuality").textContent = String(prediction.quality);
      document.getElementById("resultProduct").textContent = productName || "Not provided";
      document.getElementById("resultModel").textContent = prediction.model || "Not supplied";
      document.getElementById("resultConfidence").textContent =
        prediction.confidence === undefined ? "Not supplied" :
        (typeof prediction.confidence === "number" ? `${(prediction.confidence * 100).toFixed(1)}%` : String(prediction.confidence));
      document.getElementById("resultDescription").textContent =
        prediction.description || "Quality classification received successfully.";
      resultPanel.hidden = false;
      showMessage("Prediction completed successfully.", "success");
      resultPanel.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (error) {
      console.error("Single prediction error:", error);
      showMessage(error.message || "Unable to complete the prediction. Please try again.", "error");
    } finally {
      predictButton.disabled = false;
      clearButton.disabled = false;
      buttonText.textContent = "Analyze Ingredients";
    }
  });
});
