document.addEventListener("DOMContentLoaded", function () {
    const startBtn = document.getElementById("startTrainingBtn");
    const progressBar = document.getElementById("trainProgressBar");
    const stageLabel = document.getElementById("trainStageLabel");
    const percentLabel = document.getElementById("trainPercentLabel");
    const consoleLog = document.getElementById("trainingConsoleLog");

    startBtn.addEventListener("click", async function () {
        const split = document.getElementById("trainSplitSelect").value;
        const models = Array.from(document.querySelectorAll('input[name="trainingModels"]:checked')).map(el => el.value);
        if (!models.length) {
            stageLabel.textContent = "Select at least one model to train.";
            return;
        }
        startBtn.disabled = true;
        startBtn.textContent = "Training Models...";
        progressBar.style.width = "10%";
        percentLabel.textContent = "10%";
        stageLabel.textContent = `Training ${models.length} selected model(s)...`;
        consoleLog.textContent = `[INIT] Training ${models.join(", ")} with ${split} train/test split.\\n`;

        try {
            const res = await fetch("/api/admin/train", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify({ split, models })
            });
            const jsonData = await res.json();
            if (!res.ok || !jsonData.success) throw new Error(jsonData.message || "Training failed");
            const d = jsonData.data;
            progressBar.style.width = "100%";
            percentLabel.textContent = "100%";
            stageLabel.textContent = "Selected model training completed.";
            consoleLog.textContent = (d.logs || []).join("\\n");
        } catch (err) {
            stageLabel.textContent = "Training error";
            consoleLog.textContent += "[ERROR] " + err.message + "\\n";
        } finally {
            startBtn.disabled = false;
            startBtn.innerHTML = `Start Training Run <span>→</span>`;
        }
    });
});
