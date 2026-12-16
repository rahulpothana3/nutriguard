document.addEventListener("DOMContentLoaded", function () {

    const profileButton = document.getElementById("profileButton");
    const profileDropdown = document.getElementById("profileDropdown");
    const logoutButton = document.getElementById("logoutButton");

    async function loadUserDetails() {
        try {
            const response = await fetch("/api/auth/me", {
                method: "GET",
                credentials: "same-origin"
            });

            if (response.status === 401) {
                window.location.href = "/authentication/login.html";
                return;
            }

            if (!response.ok) {
                throw new Error("Unable to load account information.");
            }

            const result = await response.json();
            const user = result.user || result.data || result;

            const fullName = user.fullname || user.full_name || user.name || user.username || "User";
            const email = user.email || "";
            const initial = fullName.trim().charAt(0).toUpperCase() || "U";

            const welcomeEl = document.getElementById("welcomeUserName");
            const headerEl = document.getElementById("headerUserName");
            const dropdownNameEl = document.getElementById("dropdownUserName");
            const dropdownEmailEl = document.getElementById("dropdownUserEmail");
            const avatarEl = document.getElementById("profileAvatar");

            if (welcomeEl) welcomeEl.textContent = fullName;
            if (headerEl) headerEl.textContent = fullName;
            if (dropdownNameEl) dropdownNameEl.textContent = fullName;
            if (dropdownEmailEl) dropdownEmailEl.textContent = email || "Account";
            if (avatarEl) avatarEl.textContent = initial;

        } catch (error) {
            console.error("User details error:", error);
            const dropdownEmailEl = document.getElementById("dropdownUserEmail");
            if (dropdownEmailEl) {
                dropdownEmailEl.textContent = "Account information unavailable";
            }
        }
    }

    async function loadDashboardSummary() {
        const totalEl = document.getElementById("totalPredictions");
        const singleEl = document.getElementById("singlePredictions");
        const batchEl = document.getElementById("batchPredictions");
        const recentEl = document.getElementById("recentActivity");

        if (!totalEl && !singleEl && !batchEl && !recentEl) return;

        try {
            const res = await fetch("/api/predictions/history", {
                method: "GET",
                credentials: "same-origin"
            });
            if (!res.ok) return;
            const data = await res.json();
            const records = Array.isArray(data.records) ? data.records : [];

            const total = records.length;
            const single = records.filter(r => String(r.type).toLowerCase() === "single").length;
            const batch = records.filter(r => String(r.type).toLowerCase() === "batch").length;

            if (totalEl) totalEl.textContent = String(total);
            if (singleEl) singleEl.textContent = String(single);
            if (batchEl) batchEl.textContent = String(batch);

            if (recentEl && records.length > 0) {
                const top3 = records.slice(0, 3);
                recentEl.className = "recent-list-card";
                recentEl.style.cssText = "background:#fff;border:1px solid var(--border);border-radius:12px;padding:16px;display:flex;flex-direction:column;gap:10px;";
                recentEl.innerHTML = top3.map(item => `
                    <div style="display:flex;justify-content:space-between;align-items:center;gap:12px;padding:12px;background:var(--background);border:1px solid var(--border);border-radius:9px;">
                        <div>
                            <strong style="font-size:12px;color:var(--green-dark);">${String(item.product_name || "Prediction").replace(/</g, "&lt;")}</strong>
                            <p style="font-size:10px;color:var(--muted);margin-top:3px;">${String(item.text || "").slice(0, 90).replace(/</g, "&lt;")}</p>
                        </div>
                        <span style="background:var(--green-light);color:var(--green);font-size:10px;font-weight:700;padding:4px 10px;border-radius:20px;white-space:nowrap;">
                            ${String(item.quality || "Result").replace(/</g, "&lt;")}
                        </span>
                    </div>
                `).join("");
            }
        } catch (err) {
            console.warn("Dashboard summary fetch error:", err);
        }
    }

    if (profileButton && profileDropdown) {
        profileButton.addEventListener("click", function (event) {
            event.stopPropagation();
            const isOpen = profileDropdown.classList.toggle("show");
            profileButton.setAttribute("aria-expanded", String(isOpen));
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
    }

    if (logoutButton) {
        logoutButton.addEventListener("click", async function () {
            const confirmLogout = confirm("Are you sure you want to logout?");
            if (!confirmLogout) return;

            logoutButton.disabled = true;
            logoutButton.textContent = "Logging out...";

            try {
                const response = await fetch("/api/auth/logout", {
                    method: "POST",
                    credentials: "same-origin"
                });

                if (!response.ok) throw new Error("Logout failed.");
                window.location.href = "/authentication/login.html";
            } catch (error) {
                console.error("Logout error:", error);
                alert("Unable to logout. Please try again.");
                logoutButton.disabled = false;
                logoutButton.innerHTML = "<span>↪</span> Logout";
            }
        });
    }

    loadUserDetails();
    loadDashboardSummary();
});
