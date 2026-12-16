document.addEventListener("DOMContentLoaded", function () {
    const contactForm = document.getElementById("contactAdminForm");
    const senderNameInput = document.getElementById("senderName");
    const senderEmailInput = document.getElementById("senderEmail");
    const categorySelect = document.getElementById("inquiryCategory");
    const prioritySelect = document.getElementById("priorityLevel");
    const subjectInput = document.getElementById("subjectInput");
    const messageInput = document.getElementById("messageInput");
    const charCounter = document.getElementById("charCounter");
    const formFeedback = document.getElementById("formFeedback");
    const submitBtn = document.getElementById("submitSupportBtn");
    const resetBtn = document.getElementById("resetFormBtn");
    const ticketList = document.getElementById("ticketList");
    const ticketCountBadge = document.getElementById("ticketCountBadge");

    const STORAGE_KEY = "nutriguard_admin_inquiries";

    // Pre-fill user name & email from /api/auth/me
    async function prefillUserFields() {
        try {
            const response = await fetch("/api/auth/me", {
                method: "GET",
                credentials: "same-origin"
            });

            if (response.ok) {
                const result = await response.json();
                const user = result.user || result;
                if (user.fullname || user.name) {
                    senderNameInput.value = user.fullname || user.name;
                }
                if (user.email) {
                    senderEmailInput.value = user.email;
                }
            }
        } catch (err) {
            console.warn("Could not auto-fill user details:", err);
        }
    }

    // Live character counter
    messageInput.addEventListener("input", function () {
        charCounter.textContent = `${messageInput.value.length} / 1000`;
    });

    // Show status alert
    function showFeedback(message, type) {
        formFeedback.textContent = message;
        formFeedback.className = `form-feedback ${type}`;
        formFeedback.hidden = false;
    }

    // Load & render server-persisted support history.
    let serverTickets = [];
    async function renderTickets() {
        try {
            const response = await fetch("/api/support/tickets", { credentials: "same-origin" });
            const data = await response.json();
            if (response.ok) serverTickets = data.tickets || [];
        } catch (_) {}
        const tickets = serverTickets.length ? serverTickets : JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
        ticketCountBadge.textContent = tickets.length;

        if (tickets.length === 0) {
            ticketList.innerHTML = `<div class="ticket-empty">No inquiries submitted yet.</div>`;
            return;
        }

        ticketList.innerHTML = tickets.slice(0, 5).map(ticket => `
            <div class="ticket-item">
                <div class="ticket-item-top">
                    <strong>${escapeHtml(ticket.subject)}</strong>
                    <span class="ticket-status">${escapeHtml(ticket.status)}</span>
                </div>
                <p>${escapeHtml(ticket.categoryLabel)} • ${escapeHtml(ticket.date)}</p>
            </div>
        `).join("");
    }

    function escapeHtml(str) {
        const div = document.createElement("div");
        div.textContent = str;
        return div.innerHTML;
    }

    // Handle form submission
    contactForm.addEventListener("submit", async function (event) {
        event.preventDefault();
        formFeedback.hidden = true;

        const name = senderNameInput.value.trim();
        const email = senderEmailInput.value.trim();
        const category = categorySelect.value;
        const categoryLabel = categorySelect.options[categorySelect.selectedIndex]?.text || "General";
        const priority = prioritySelect.value;
        const subject = subjectInput.value.trim();
        const message = messageInput.value.trim();

        if (!name || !email || !category || !subject || !message) {
            showFeedback("Please fill in all required fields before sending.", "error");
            return;
        }

        submitBtn.disabled = true;
        submitBtn.innerHTML = `Sending...`;

        const payload = { name, email, category, priority, subject, message };

        try {
            // Send to backend API (falls back gracefully if endpoint is not yet wired)
            const response = await fetch("/api/support/contact", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify(payload)
            });

            const result = await response.json();
            if (!response.ok || !result.success) {
                throw new Error(result.message || "Server error while submitting inquiry.");
            }

            await renderTickets();
            showFeedback("Your message has been sent to the NutriGuard Administrator.", "success");

            // Reset message fields while keeping user name/email intact
            categorySelect.value = "";
            prioritySelect.value = "normal";
            subjectInput.value = "";
            messageInput.value = "";
            charCounter.textContent = "0 / 1000";

        } catch (error) {
            console.error("Contact submission error:", error);
            showFeedback("Unable to send message right now. Please try again later.", "error");
        } finally {
            submitBtn.disabled = false;
            submitBtn.innerHTML = `Send Message <span>→</span>`;
        }
    });

    resetBtn.addEventListener("click", function () {
        formFeedback.hidden = true;
        charCounter.textContent = "0 / 1000";
    });

    prefillUserFields();
    renderTickets();
});