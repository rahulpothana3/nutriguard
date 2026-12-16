document.addEventListener("DOMContentLoaded", function () {
    let users = [];
    const tbody = document.getElementById("userManagementBody");
    const searchInput = document.getElementById("userSearchInput");
    const roleFilter = document.getElementById("roleFilterSelect");

    function updateCounters() {
        document.getElementById("umTotalCount").textContent = String(users.length);
        document.getElementById("umActiveCount").textContent = String(users.filter(u => u.active !== false).length);
        document.getElementById("umAdminCount").textContent = String(users.filter(u => u.role === "admin").length);
    }

    function renderUsers() {
        const q = searchInput.value.trim().toLowerCase();
        const rf = roleFilter.value;

        const filtered = users.filter(u => {
            const matchText =
                String(u.fullname || "").toLowerCase().includes(q) ||
                String(u.email || "").toLowerCase().includes(q) ||
                String(u.designation || "").toLowerCase().includes(q);
            const matchRole = rf === "all" || u.role === rf;
            return matchText && matchRole;
        });

        tbody.innerHTML = filtered.map(u => {
            const isActive = u.active !== false;
            return `
            <tr>
                <td><strong>${u.fullname}</strong></td>
                <td>${u.email}</td>
                <td>${u.designation || "QA Analyst"}</td>
                <td><span class="pill ${u.role}">${String(u.role).toUpperCase()}</span></td>
                <td>${u.analyses ?? 0}</td>
                <td><span class="pill ${isActive ? "active" : "danger"}">${isActive ? "Active" : "Suspended"}</span></td>
                <td>
                    <div class="user-action-group">
                        <button type="button" class="secondary-button table-btn" onclick="toggleUserRole('${u.email}')">
                            Switch Role
                        </button>
                        <button type="button" class="secondary-button table-btn" onclick="toggleUserStatus('${u.email}')">
                            ${isActive ? "Suspend" : "Activate"}
                        </button>
                    </div>
                </td>
            </tr>`;
        }).join("");

        updateCounters();
    }

    async function fetchUsers() {
        try {
            const res = await fetch("/api/admin/users", { credentials: "same-origin" });
            const jsonData = await res.json();
            if (res.ok && jsonData.success) {
                users = jsonData.users || [];
                renderUsers();
            }
        } catch (err) {
            console.error("Fetch users error:", err);
        }
    }

    window.toggleUserRole = async function (email) {
        const user = users.find(u => u.email === email);
        if (!user) return;
        const nextRole = user.role === "admin" ? "user" : "admin";
        const res = await fetch(`/api/admin/users/${encodeURIComponent(email)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({ role: nextRole })
        });
        if (res.ok) await fetchUsers();
    };

    window.toggleUserStatus = async function (email) {
        const user = users.find(u => u.email === email);
        if (!user) return;
        const nextActive = user.active === false ? true : false;
        const res = await fetch(`/api/admin/users/${encodeURIComponent(email)}`, {
            method: "PUT",
            headers: { "Content-Type": "application/json" },
            credentials: "same-origin",
            body: JSON.stringify({ active: nextActive })
        });
        if (res.ok) await fetchUsers();
    };


    const complaintsHost = document.getElementById("complaintsList");
    const complaintsStatus = document.getElementById("complaintsStatus");
    const refreshComplaintsBtn = document.getElementById("refreshComplaintsBtn");
    const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, ch =>
        ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));

    async function fetchComplaints() {
        if (!complaintsHost) return;
        complaintsStatus.textContent = "Loading user complaints…";
        try {
            const response = await fetch("/api/admin/support/tickets", { credentials: "same-origin" });
            const payload = await response.json();
            if (!response.ok || !payload.success) throw new Error(payload.message || "Unable to load complaints.");
            const tickets = payload.tickets || [];
            complaintsStatus.textContent = `${tickets.length} complaint(s) and support request(s) received`;
            complaintsHost.innerHTML = tickets.length ? tickets.map(ticket => `
                <article class="complaint-card">
                    <div class="complaint-heading">
                        <div><strong>${escapeHtml(ticket.subject)}</strong><small>${escapeHtml(ticket.name)} · ${escapeHtml(ticket.user_email)} · ${escapeHtml(ticket.created_at)}</small></div>
                        <span class="complaint-priority">${escapeHtml(ticket.priority || "normal")}</span>
                    </div>
                    <p>${escapeHtml(ticket.message)}</p>
                    <div class="complaint-meta">Ticket: ${escapeHtml(ticket.id)} · ${escapeHtml(ticket.category)} · Reply to: ${escapeHtml(ticket.contact_email)}</div>
                </article>`).join("") : "<p class='complaints-empty'>No complaints or support requests have been submitted yet.</p>";
        } catch (error) {
            complaintsStatus.textContent = error.message;
            complaintsHost.innerHTML = "";
        }
    }
    if (refreshComplaintsBtn) refreshComplaintsBtn.addEventListener("click", fetchComplaints);

    searchInput.addEventListener("input", renderUsers);
    roleFilter.addEventListener("change", renderUsers);

    fetchUsers();
    fetchComplaints();
});
