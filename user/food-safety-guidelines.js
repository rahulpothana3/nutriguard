document.addEventListener("DOMContentLoaded", function () {
    const searchInput = document.getElementById("guidelineSearch");
    const clearSearchBtn = document.getElementById("clearSearchBtn");
    const filterChips = document.querySelectorAll(".chip");
    const sections = document.querySelectorAll(".guideline-section");
    const accordionTriggers = document.querySelectorAll(".accordion-trigger");
    const tableRows = document.querySelectorAll("#additivesTable tbody tr");
    const gradeCards = document.querySelectorAll(".grade-card");
    const accordionItems = document.querySelectorAll(".accordion-item");

    let activeFilter = "all";

    // Accordion toggle
    accordionTriggers.forEach(trigger => {
        trigger.addEventListener("click", function () {
            const item = trigger.closest(".accordion-item");
            const panel = item.querySelector(".accordion-panel");
            const icon = trigger.querySelector(".accordion-icon");
            const isOpen = trigger.getAttribute("aria-expanded") === "true";

            trigger.setAttribute("aria-expanded", String(!isOpen));
            panel.hidden = isOpen;
            icon.textContent = isOpen ? "+" : "−";
            item.classList.toggle("open", !isOpen);
        });
    });

    // Category chip filtering
    filterChips.forEach(chip => {
        chip.addEventListener("click", function () {
            filterChips.forEach(c => c.classList.remove("active"));
            chip.classList.add("active");
            activeFilter = chip.dataset.filter;
            applyFilters();
        });
    });

    // Search input filtering
    searchInput.addEventListener("input", function () {
        clearSearchBtn.hidden = searchInput.value.trim().length === 0;
        applyFilters();
    });

    clearSearchBtn.addEventListener("click", function () {
        searchInput.value = "";
        clearSearchBtn.hidden = true;
        applyFilters();
        searchInput.focus();
    });

    function applyFilters() {
        const query = searchInput.value.trim().toLowerCase();

        // Filter sections by category
        sections.forEach(section => {
            const categories = (section.dataset.category || "").split(" ");
            const matchesCategory = activeFilter === "all" || categories.includes(activeFilter);
            section.style.display = matchesCategory ? "" : "none";
        });

        // Filter individual items inside visible sections when searching
        gradeCards.forEach(card => {
            const matchesText = !query || card.textContent.toLowerCase().includes(query);
            card.style.display = matchesText ? "" : "none";
        });

        tableRows.forEach(row => {
            const matchesText = !query || row.textContent.toLowerCase().includes(query);
            row.style.display = matchesText ? "" : "none";
        });

        accordionItems.forEach(item => {
            const itemCats = (item.dataset.category || "").split(" ");
            const matchesCat = activeFilter === "all" || itemCats.includes(activeFilter);
            const matchesText = !query || item.textContent.toLowerCase().includes(query);
            item.style.display = (matchesCat && matchesText) ? "" : "none";

            // Auto-expand matching accordion items during search
            if (query && matchesText) {
                const trigger = item.querySelector(".accordion-trigger");
                const panel = item.querySelector(".accordion-panel");
                const icon = trigger.querySelector(".accordion-icon");
                trigger.setAttribute("aria-expanded", "true");
                panel.hidden = false;
                icon.textContent = "−";
            }
        });
    }
});