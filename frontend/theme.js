
(() => {

    const STORAGE_KEY = "fintrack-theme";

    function applyTheme(theme) {

        document.documentElement.dataset.theme = theme;

    }

    function getTheme() {

        const saved = localStorage.getItem(STORAGE_KEY);

        return ["light", "dark", "system"].includes(saved)
            ? saved
            : "light";
    }

    const systemTheme = window.matchMedia(
        "(prefers-color-scheme: dark)"
    );

    function updateTheme() {

        const preference = getTheme();

        const theme = preference === "system"
            ? (systemTheme.matches ? "dark" : "light")
            : preference;

        applyTheme(theme);
    }

    updateTheme();

    systemTheme.addEventListener("change", updateTheme);

    document.addEventListener("DOMContentLoaded", () => {

        const selector =
            document.getElementById("theme-select");

        if (!selector) return;

        selector.value = getTheme();

        selector.addEventListener("change", () => {

            localStorage.setItem(
                STORAGE_KEY,
                selector.value
            );

            updateTheme();
        });
    });

})();
