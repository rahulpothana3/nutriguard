document.addEventListener("DOMContentLoaded", function () {

    // Set to false once your backend exists (see loadRecords below)
    const USE_MOCK = false;

    const $ = (id) => document.getElementById(id);

    const profileButton = $("profileButton");
    const profileDropdown = $("profileDropdown");
    const logoutButton = $("logoutButton");

    let allRecords = [];
    let filtered = [];

    /* ---------------- helpers ---------------- */

    function el(tag, cls, text) {
        const e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text !== undefined) e.textContent = text;
        return e;
    }

    function toast(msg) {
        const t = $("toast");
        t.textContent = msg;
        t.classList.add("show");
        setTimeout(() => t.classList.remove("show"), 2600);
    }

    function download(name, content, type) {
        const url = URL.createObjectURL(new Blob([content], { type }));
        const a = document.createElement("a");
        a.href = url;
        a.download = name;
        document.body.appendChild(a);
        a.click();
        a.remove();
        URL.revokeObjectURL(url);
    }

    // Quote CSV cells and block spreadsheet formula injection
    function csvCell(value) {
        let s = String(value ?? "");
        if (/^[=+\-@]/.test(s)) s = "'" + s;
        return '"' + s.replace(/"/g, '""') + '"';
    }

    const percent = (c) => Math.round(Number(c) * 100) + "%";
    const stamp = () => new Date().toISOString().slice(0, 10);

    /* ---------------- user details ---------------- */

    async function loadUserDetails() {
        try {
            let user;

            if (false) {
                user = {};
            } else {
                const response = await fetch("/api/auth/me", {
                    method: "GET",
                    credentials: "same-origin"
                });

                if (response.status === 401) {
                    window.location.href = "/authentication/login.html";
                    return;
                }
                if (!response.ok) throw new Error("Unable to load account information.");

                const result = await response.json();
                user = result.user || result;
            }

            const fullName = user.fullname || user.name || "User";

            $("headerUserName").textContent = fullName;
            $("dropdownUserName").textContent = fullName;
            $("dropdownUserEmail").textContent = user.email || "";
            $("profileAvatar").textContent = fullName.trim().charAt(0).toUpperCase() || "U";

        } catch (error) {
            console.error("User details error:", error);
            $("dropdownUserEmail").textContent = "Account information unavailable";
        }
    }

    /* ---------------- load records ---------------- */

    async function loadRecords() {
        if (USE_MOCK) {
            let saved = [];
            try { saved = JSON.parse(localStorage.getItem("ng_predictions")) || []; } catch (e) {}

            // Sample data so the page is not empty while you build
            if (!saved.length) {
                const now = Date.now(), day = 86400000;
                saved = [
                    { text: "Wheat flour, palm oil, sugar, salt, preservative (E211)", quality: "Medium", confidence: 0.78, type: "single", created_at: new Date(now - 1 * day).toISOString() },
                    { text: "Milk, cocoa butter, cocoa mass, soy lecithin", quality: "High", confidence: 0.91, type: "single", created_at: new Date(now - 2 * day).toISOString() },
                    { text: "Sugar, artificial colour (E110), artificial flavour, hydrogenated fat", quality: "Low", confidence: 0.86, type: "batch", created_at: new Date(now - 4 * day).toISOString() },
                    { text: "Whole oats, honey, almonds", quality: "High", confidence: 0.94, type: "batch", created_at: new Date(now - 6 * day).toISOString() }
                ];
            }
            return saved;
        }

        // Real backend: expected response { predictions: [{ text, quality, confidence, type, created_at }] }
        const response = await fetch("/api/predictions", { credentials: "same-origin" });

        if (response.status === 401) {
            window.location.href = "/authentication/login.html";
            return [];
        }
        if (!response.ok) throw new Error("Unable to load predictions.");

        const data = await response.json();
        return data.predictions || data;
    }

    /* ---------------- filtering & rendering ---------------- */

    function applyFilters() {
        const from = $("fromDate").value;
        const to = $("toDate").value;
        const grade = $("gradeFilter").value;
        const type = $("typeFilter").value;
        const error = $("filterError");

        error.textContent = "";

        if (from && to && from > to) {
            error.textContent = "The From date must be before the To date.";
            filtered = [];
            render();
            return;
        }

        const fromTime = from ? new Date(from + "T00:00:00").getTime() : -Infinity;
        const toTime = to ? new Date(to + "T23:59:59").getTime() : Infinity;

        filtered = allRecords.filter((r) => {
            const t = new Date(r.created_at).getTime();
            return t >= fromTime && t <= toTime &&
                (!grade || r.quality === grade) &&
                (!type || r.type === type);
        });

        render();
    }

    function render() {
        const high = filtered.filter((r) => r.quality === "High").length;

        $("sumTotal").textContent = filtered.length;
        $("sumHigh").textContent = high;
        $("sumOther").textContent = filtered.length - high;

        const body = $("reportBody");
        body.replaceChildren();

        $("reportEmpty").hidden = filtered.length > 0;

        filtered.slice(0, 50).forEach((r) => {
            const tr = el("tr");
            tr.append(
                el("td", "", new Date(r.created_at).toLocaleString()),
                el("td", "text-cell", r.text),
                el("td", "", r.type)
            );

            const tdQuality = el("td");
            tdQuality.appendChild(
                el("span", "quality-badge grade-" + String(r.quality).toLowerCase(), r.quality)
            );

            tr.append(tdQuality, el("td", "", percent(r.confidence)));
            body.appendChild(tr);
        });

        const has = filtered.length > 0;
        ["downloadCsv", "downloadJson", "printPdf"].forEach((id) => { $(id).disabled = !has; });
    }

    /* ---------------- exports ---------------- */

    $("downloadCsv").addEventListener("click", function () {
        const lines = ["date,type,ingredients,quality,confidence"].concat(
            filtered.map((r) => [
                csvCell(r.created_at), csvCell(r.type), csvCell(r.text),
                csvCell(r.quality), csvCell(percent(r.confidence))
            ].join(","))
        );
        download("nutriguard-report-" + stamp() + ".csv", lines.join("\n"), "text/csv");
        toast("CSV report downloaded");
    });

    $("downloadJson").addEventListener("click", function () {
        const distribution = { High: 0, Medium: 0, Low: 0 };
        filtered.forEach((r) => { distribution[r.quality] = (distribution[r.quality] || 0) + 1; });

        const summary = {
            generated_at: new Date().toISOString(),
            filters: {
                from: $("fromDate").value || null,
                to: $("toDate").value || null,
                grade: $("gradeFilter").value || null,
                type: $("typeFilter").value || null
            },
            total: filtered.length,
            distribution
        };
        download("nutriguard-summary-" + stamp() + ".json", JSON.stringify(summary, null, 2), "application/json");
        toast("JSON summary downloaded");
    });

    $("printPdf").addEventListener("click", function () {
        window.print();
    });

    $("resetFilters").addEventListener("click", function () {
        $("fromDate").value = "";
        $("toDate").value = "";
        $("gradeFilter").value = "";
        $("typeFilter").value = "";
        applyFilters();
    });

    ["fromDate", "toDate", "gradeFilter", "typeFilter"].forEach((id) => {
        $(id).addEventListener("change", applyFilters);
    });

    /* ---------------- profile dropdown ---------------- */

    profileButton.addEventListener("click", function (event) {
        event.stopPropagation();
        const isOpen = profileDropdown.classList.toggle("show");
        profileButton.setAttribute("aria-expanded", isOpen);
    });

    document.addEventListener("click", function (event) {
        if (!profileDropdown.contains(event.target) && !profileButton.contains(event.target)) {
            profileDropdown.classList.remove("show");
            profileButton.setAttribute("aria-expanded", "false");
        }
    });

    document.addEventListener("keydown", function (event) {
        if (event.key === "Escape") {
            profileDropdown.classList.remove("show");
            profileButton.setAttribute("aria-expanded", "false");
        }
    });

    /* ---------------- logout ---------------- */

    logoutButton.addEventListener("click", async function () {
        if (!confirm("Are you sure you want to logout?")) return;

        const originalLabel = logoutButton.innerHTML;
        logoutButton.disabled = true;
        logoutButton.textContent = "Logging out...";

        try {
            if (!USE_MOCK) {
                const response = await fetch("/api/auth/logout", {
                    method: "POST",
                    credentials: "same-origin"
                });
                if (!response.ok) throw new Error("Logout failed.");
            }
            window.location.href = "/authentication/login.html";
        } catch (error) {
            console.error("Logout error:", error);
            alert("Unable to logout. Please try again.");
            logoutButton.disabled = false;
            logoutButton.innerHTML = originalLabel;
        }
    });

    /* ---------------- initialize ---------------- */

    loadUserDetails();

    loadRecords()
        .then((records) => { allRecords = records; applyFilters(); })
        .catch((error) => {
            console.error("Records error:", error);
            toast("Unable to load prediction records");
            allRecords = [];
            applyFilters();
        });

});
