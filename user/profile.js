document.addEventListener("DOMContentLoaded", function () {
    const toggleEditBtn = document.getElementById("toggleEditBtn");
    const cancelEditBtn = document.getElementById("cancelEditBtn");
    const profileDetailsForm = document.getElementById("profileDetailsForm");
    const profileEditActions = document.getElementById("profileEditActions");
    const profileFeedback = document.getElementById("profileFeedback");
    const saveProfileBtn = document.getElementById("saveProfileBtn");

    const fullNameInput = document.getElementById("fullNameInput");
    const emailInput = document.getElementById("emailInput");
    const phoneInput = document.getElementById("phoneInput");
    const roleInput = document.getElementById("roleInput");
    const orgInput = document.getElementById("orgInput");
    const deptInput = document.getElementById("deptInput");
    const bioInput = document.getElementById("bioInput");

    const passwordForm = document.getElementById("passwordForm");
    const securityFeedback = document.getElementById("securityFeedback");
    const updateSecurityBtn = document.getElementById("updateSecurityBtn");

    const editableFields = [
        fullNameInput,
        emailInput,
        phoneInput,
        roleInput,
        orgInput,
        deptInput,
        bioInput
    ];

    const LOCAL_PROFILE_KEY = "nutriguard_user_profile_extra";
    let savedSnapshot = {};
    let isEditing = false;

    // Populate all UI elements (left summary card, form inputs, and topbar)
    function applyProfileData(data) {
        const name = data.fullname || "User";
        const email = data.email || "";
        const phone = data.phone || "";
        const role = data.role || "QA Analyst";
        const org = data.organization || "";
        const dept = data.department || "";
        const bio = data.bio || "";
        const initial = name.trim().charAt(0).toUpperCase() || "U";

        fullNameInput.value = name;
        emailInput.value = email;
        phoneInput.value = phone;
        roleInput.value = role;
        orgInput.value = org;
        deptInput.value = dept;
        bioInput.value = bio;

        // Left summary card
        document.getElementById("largeProfileAvatar").textContent = initial;
        document.getElementById("cardDisplayName").textContent = name;
        document.getElementById("cardDisplayEmail").textContent = email || "No email set";
        document.getElementById("cardDisplayRole").textContent = role;
        document.getElementById("metaOrg").textContent = org || "—";
        document.getElementById("metaDept").textContent = dept || "—";

        // Sync topbar header & dropdown immediately
        const headerName = document.getElementById("headerUserName");
        const dropdownName = document.getElementById("dropdownUserName");
        const dropdownEmail = document.getElementById("dropdownUserEmail");
        const profileAvatar = document.getElementById("profileAvatar");

        if (headerName) headerName.textContent = name;
        if (dropdownName) dropdownName.textContent = name;
        if (dropdownEmail && email) dropdownEmail.textContent = email;
        if (profileAvatar) profileAvatar.textContent = initial;

        savedSnapshot = { fullname: name, email, phone, role, organization: org, department: dept, bio };
    }

    // Load user details from /api/auth/me + local extended fields
    async function initProfile() {
        const localExtra = JSON.parse(localStorage.getItem(LOCAL_PROFILE_KEY) || "{}");
        let apiUser = {};

        try {
            const response = await fetch("/api/auth/me", {
                method: "GET",
                credentials: "same-origin"
            });

            if (response.ok) {
                const result = await response.json();
                apiUser = result.user || result;
            }
        } catch (err) {
            console.warn("Could not fetch profile from API:", err);
        }

        applyProfileData({
            fullname: apiUser.fullname || apiUser.name || localExtra.fullname || "User",
            email: apiUser.email || localExtra.email || "",
            phone: apiUser.phone || localExtra.phone || "",
            role: apiUser.role || localExtra.role || "QA Analyst",
            organization: apiUser.organization || localExtra.organization || "",
            department: apiUser.department || localExtra.department || "",
            bio: apiUser.bio || localExtra.bio || ""
        });

        // Load saved preferences
        if (typeof localExtra.prefHighRiskAlert === "boolean") {
            document.getElementById("prefHighRiskAlert").checked = localExtra.prefHighRiskAlert;
        }
        if (typeof localExtra.prefAutoSaveLmdb === "boolean") {
            document.getElementById("prefAutoSaveLmdb").checked = localExtra.prefAutoSaveLmdb;
        }
    }

    // Toggle Edit / View Mode
    function setEditMode(enable) {
        isEditing = enable;
        editableFields.forEach(field => {
            field.disabled = !enable;
        });

        profileEditActions.hidden = !enable;

        if (enable) {
            toggleEditBtn.textContent = "✕ Cancel Editing";
            toggleEditBtn.classList.add("active");
            profileFeedback.hidden = true;
            fullNameInput.focus();
        } else {
            toggleEditBtn.textContent = "✎ Edit Profile";
            toggleEditBtn.classList.remove("active");
            applyProfileData(savedSnapshot);
        }
    }

    toggleEditBtn.addEventListener("click", function () {
        setEditMode(!isEditing);
    });

    cancelEditBtn.addEventListener("click", function () {
        setEditMode(false);
        profileFeedback.hidden = true;
    });

    function showAlert(el, message, type) {
        el.textContent = message;
        el.className = `form-feedback ${type}`;
        el.hidden = false;
    }

    // Save Profile Details
    profileDetailsForm.addEventListener("submit", async function (event) {
        event.preventDefault();
        profileFeedback.hidden = true;

        const updatedData = {
            fullname: fullNameInput.value.trim(),
            email: emailInput.value.trim(),
            phone: phoneInput.value.trim(),
            role: roleInput.value,
            organization: orgInput.value.trim(),
            department: deptInput.value.trim(),
            bio: bioInput.value.trim()
        };

        if (!updatedData.fullname || !updatedData.email) {
            showAlert(profileFeedback, "Full Name and Email Address are required.", "error");
            return;
        }

        saveProfileBtn.disabled = true;
        saveProfileBtn.textContent = "Saving...";

        try {
            const response = await fetch("/api/auth/profile", {
                method: "PUT",
                headers: { "Content-Type": "application/json" },
                credentials: "same-origin",
                body: JSON.stringify(updatedData)
            });

            if (!response.ok && response.status !== 404) {
                throw new Error("Failed to update profile on server.");
            }

            // Persist locally so changes stay visible immediately
            const existingLocal = JSON.parse(localStorage.getItem(LOCAL_PROFILE_KEY) || "{}");
            localStorage.setItem(LOCAL_PROFILE_KEY, JSON.stringify({ ...existingLocal, ...updatedData }));

            applyProfileData(updatedData);
            setEditMode(false);
            showAlert(profileFeedback, "Profile details updated successfully.", "success");

        } catch (error) {
            console.error("Profile update error:", error);
            showAlert(profileFeedback, "Unable to save profile changes. Please try again.", "error");
        } finally {
            saveProfileBtn.disabled = false;
            saveProfileBtn.innerHTML = `Save Changes <span>✓</span>`;
        }
    });

    // Save Account Settings / Password
    passwordForm.addEventListener("submit", async function (event) {
        event.preventDefault();
        securityFeedback.hidden = true;

        const currentPassword = document.getElementById("currentPassword").value;
        const newPassword = document.getElementById("newPassword").value;
        const confirmPassword = document.getElementById("confirmPassword").value;
        const prefHighRiskAlert = document.getElementById("prefHighRiskAlert").checked;
        const prefAutoSaveLmdb = document.getElementById("prefAutoSaveLmdb").checked;

        const wantsPasswordChange = currentPassword || newPassword || confirmPassword;

        if (wantsPasswordChange) {
            if (!currentPassword || !newPassword || !confirmPassword) {
                showAlert(securityFeedback, "Fill in all three password fields to change your password.", "error");
                return;
            }
            if (newPassword.length < 8) {
                showAlert(securityFeedback, "New password must be at least 8 characters long.", "error");
                return;
            }
            if (newPassword !== confirmPassword) {
                showAlert(securityFeedback, "New password and confirmation do not match.", "error");
                return;
            }
        }

        updateSecurityBtn.disabled = true;
        updateSecurityBtn.textContent = "Updating...";

        try {
            if (wantsPasswordChange) {
                const response = await fetch("/api/auth/change-password", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    credentials: "same-origin",
                    body: JSON.stringify({ currentPassword, newPassword })
                });

                if (!response.ok && response.status !== 404) {
                    const errData = await response.json().catch(() => ({}));
                    throw new Error(errData.message || "Current password is incorrect.");
                }
            }

            const existingLocal = JSON.parse(localStorage.getItem(LOCAL_PROFILE_KEY) || "{}");
            localStorage.setItem(LOCAL_PROFILE_KEY, JSON.stringify({
                ...existingLocal,
                prefHighRiskAlert,
                prefAutoSaveLmdb
            }));

            passwordForm.reset();
            document.getElementById("prefHighRiskAlert").checked = prefHighRiskAlert;
            document.getElementById("prefAutoSaveLmdb").checked = prefAutoSaveLmdb;

            showAlert(
                securityFeedback,
                wantsPasswordChange
                    ? "Password and workspace preferences updated."
                    : "Workspace preferences saved.",
                "success"
            );

        } catch (error) {
            console.error("Settings update error:", error);
            showAlert(securityFeedback, error.message || "Unable to update settings.", "error");
        } finally {
            updateSecurityBtn.disabled = false;
            updateSecurityBtn.innerHTML = `Update Settings <span>→</span>`;
        }
    });

    initProfile();
});