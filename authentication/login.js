
const loginForm = document.getElementById("loginForm");
const passwordInput = document.getElementById("password");
const togglePassword = document.getElementById("togglePassword");
const message = document.getElementById("message");
const adminLoginBtn = document.getElementById("adminLoginBtn");

// Default login mode
let loginMode = "user";

// Show / Hide Password
togglePassword.addEventListener("click", function () {

    if (passwordInput.type === "password") {
        passwordInput.type = "text";
        this.textContent = "Hide";
    } else {
        passwordInput.type = "password";
        this.textContent = "Show";
    }

});

// Admin Login button
if (adminLoginBtn) {

    adminLoginBtn.addEventListener("click", function () {

        // Switch to admin login mode
        loginMode = "admin";

        sessionStorage.setItem("loginMode", "admin");

        // Update heading
        document.querySelector(".login-heading h2").textContent =
            "Admin Sign In";

        document.querySelector(".login-heading p").textContent =
            "Enter administrator credentials to continue.";

        // Update login button
        document.querySelector(".login-btn").innerHTML =
            'Admin Sign In <span>→</span>';

        // Hide registration and admin option
        document.querySelector(".register-link").style.display = "none";
        adminLoginBtn.parentElement.style.display = "none";

        // Clear previous message
        message.textContent = "";

        // Focus email field
        document.getElementById("email").focus();

    });

}

// Login
loginForm.addEventListener("submit", async function (event) {

    event.preventDefault();

    const email = document.getElementById("email").value.trim();
    const password = passwordInput.value;

    if (!email || !password) {
        showMessage("Please enter your email and password.", "error");
        return;
    }

    const loginButton = loginForm.querySelector(
        'button[type="submit"]'
    );

    loginButton.disabled = true;

    loginButton.textContent =
        loginMode === "admin" ? "Verifying Admin..." : "Signing In...";

    try {

        const response = await fetch("/api/auth/login", {

            method: "POST",

            headers: {
                "Content-Type": "application/json"
            },

            body: JSON.stringify({
                email: email,
                password: password,
                login_mode: loginMode
            })

        });

        const result = await response.json();

        if (!response.ok) {

            showMessage(
                result.message || "Invalid login credentials.",
                "error"
            );

            return;
        }

        showMessage("Login successful! Redirecting...", "success");

        // Redirect according to selected login mode
        if (loginMode === "admin") {

            window.location.href = "/admin/admin-dashboard.html";

        } else {

            window.location.href = "/user/dashboard.html";

        }

    } catch (error) {

        showMessage(
            "Unable to connect to the server. Please try again.",
            "error"
        );

    } finally {

        loginButton.disabled = false;

        loginButton.innerHTML =
            loginMode === "admin"
                ? 'Admin Sign In <span>→</span>'
                : 'Sign In <span>→</span>';

    }

});

// Display messages
function showMessage(text, type) {

    message.textContent = text;

    message.style.color =
        type === "error" ? "#d9534f" : "#26794f";

}

// Forgot Password
document.getElementById("forgotPassword").addEventListener(
    "click",
    function (event) {

        event.preventDefault();

        showMessage(
            "Password recovery will be available in a future update.",
            "error"
        );

    }
);
