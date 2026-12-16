
const registerForm = document.getElementById("registerForm");
const message = document.getElementById("message");

function showMessage(text, type) {
    message.textContent = text;
    message.style.color =
        type === "error" ? "#d9534f" : "#26794f";
}

// Show / Hide Password
document.querySelectorAll(".toggle-password").forEach(button => {
    button.addEventListener("click", function () {
        const field = document.getElementById(this.dataset.target);

        if (field.type === "password") {
            field.type = "text";
            this.textContent = "Hide";
        } else {
            field.type = "password";
            this.textContent = "Show";
        }
    });
});

// Registration
registerForm.addEventListener("submit", async function (event) {
    event.preventDefault();

    const fullname = document.getElementById("fullname").value.trim();
    const email = document.getElementById("email").value.trim();
    const password = document.getElementById("password").value;
    const confirmPassword =
        document.getElementById("confirmPassword").value;
    const terms = document.getElementById("terms").checked;

    if (fullname.length < 2) {
        showMessage("Enter a valid full name.", "error");
        return;
    }

    if (password.length < 8) {
        showMessage("Password must contain at least 8 characters.", "error");
        return;
    }

    if (password !== confirmPassword) {
        showMessage("Passwords do not match.", "error");
        return;
    }

    if (!terms) {
        showMessage("Please accept the Terms and Conditions.", "error");
        return;
    }

    const submitButton = registerForm.querySelector(
        'button[type="submit"]'
    );

    submitButton.disabled = true;
    submitButton.textContent = "Creating Account...";

    try {
        const response = await fetch("/api/auth/register", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({
                fullname,
                email,
                password
            })
        });

        const result = await response.json();

        if (!response.ok) {
            showMessage(result.message, "error");
            return;
        }

        showMessage(
            "Account created successfully! Redirecting to login...",
            "success"
        );

        registerForm.reset();

        setTimeout(() => {
            window.location.href = "login.html";
        }, 1500);

    } catch (error) {
        showMessage(
            "Unable to connect to the server. Please try again.",
            "error"
        );
    } finally {
        submitButton.disabled = false;
        submitButton.innerHTML = 'Create Account <span>→</span>';
    }
});

