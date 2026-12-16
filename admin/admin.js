document.addEventListener("DOMContentLoaded", function () {
    const profileButton = document.getElementById("profileButton");
    const profileDropdown = document.getElementById("profileDropdown");
    const logoutButton = document.getElementById("logoutButton");

    async function loadAdminDetails() {
        try {
            const response = await fetch("/api/auth/me", {
                method: "GET",
                credentials: "same-origin"
            });

            if (response.status === 401) {
                window.location.href = "/authentication/login.html";
                return;
            }

            if (response.ok) {
                const result = await response.json();
                const user = result.user || result;

                if (user.role && user.role !== "admin") {
                    window.location.href = "/user/dashboard.html";
                    return;
                }

                const fullName = user.fullname || user.name || "Administrator";
                const email = user.email || "admin@nutriguard.in";
                const initial = fullName.trim().charAt(0).toUpperCase() || "A";

                document.getElementById("headerUserName").textContent = fullName;
                document.getElementById("dropdownUserName").textContent = fullName;
                document.getElementById("dropdownUserEmail").textContent = email;
                document.getElementById("profileAvatar").textContent = initial;
            }
        } catch (error) {
            console.error("Admin session load error:", error);
        }
    }

    if (profileButton && profileDropdown) {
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
    }

    if (logoutButton) {
        logoutButton.addEventListener("click", async function () {
            if (!confirm("Are you sure you want to logout?")) return;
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
                alert("Unable to logout. Please try again.");
                logoutButton.disabled = false;
                logoutButton.innerHTML = "<span>↪</span> Logout";
            }
        });
    }

    loadAdminDetails();
});
