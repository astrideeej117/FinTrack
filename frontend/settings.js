
// ============================================
// SETTINGS
// ============================================

let settingsCategories = [];

const byId = id => document.getElementById(id);


// Display feedback

function showSettingsMessage(id, message, className = "") {

    const element = byId(id);

    element.textContent = message;
    element.className = className;
}


// Render categories

function renderCategories() {

    const income = byId("income-categories");
    const expenses = byId("expense-categories");

    income.replaceChildren();
    expenses.replaceChildren();

    for (const category of settingsCategories) {

        const item = document.createElement("div");
        item.className = "category-item";

        const dot = document.createElement("span");

        dot.className =
            "category-dot " + category.type;

        const name = document.createElement("span");

        name.textContent = category.name;

        item.append(dot, name);

        if (category.type === "income") {

            income.appendChild(item);

        } else {

            expenses.appendChild(item);
        }
    }
}


// Retrieve categories

async function loadCategories() {

    settingsCategories =
        await apiRequest("/categories");

    renderCategories();
}


// Create a custom category

async function handleCategorySubmit(event) {

    event.preventDefault();

    const button = byId("save-category");

    if (button.disabled) return;

    const name = byId("category-name").value.trim();

    const type = byId("category-type").value;

    if (!name) {

        showSettingsMessage(
            "category-message",
            "Please enter a category name.",
            "negative"
        );

        return;
    }

    button.disabled = true;

    showSettingsMessage(
        "category-message",
        "Saving category..."
    );

    try {

        const category = await apiRequest(
            "/categories",
            "POST",
            { name, type }
        );

        settingsCategories.push(category);

        renderCategories();

        byId("category-form").reset();

        showSettingsMessage(
            "category-message",
            "Category created successfully.",
            "positive"
        );

    } catch (error) {

        showSettingsMessage(
            "category-message",
            error.message,
            "negative"
        );

    } finally {

        button.disabled = false;
    }
}


// ============================================
// CSV EXPORT
// ============================================


// Escape spreadsheet text safely

function escapeCSV(value) {

    let text = String(value ?? "");

    // Reduce spreadsheet formula injection risk

    if (/^\s*[=+\-@]|^[\t\r\n]/.test(text)) {

        text = "'" + text;
    }

    return '"' + text.replace(/"/g, '""') + '"';
}


// Export transactions

async function exportTransactions() {

    const button = byId("export-transactions");

    button.disabled = true;

    showSettingsMessage(
        "export-message",
        "Preparing spreadsheet..."
    );

    try {

        const transactions =
            await apiRequest("/transactions");

        const headers = [
            "Transaction ID",
            "Description",
            "Category",
            "Type",
            "Amount (CAD)",
            "Date"
        ];

        const rows = transactions.map(transaction => {

            const amount =
                transaction.amount_cents / 100;

            const signedAmount =
                transaction.type === "expense"
                    ? -amount
                    : amount;

            return [
                transaction.transaction_id,
                escapeCSV(transaction.description),
                escapeCSV(transaction.category),
                escapeCSV(transaction.type),
                signedAmount.toFixed(2),
                escapeCSV(transaction.transaction_date)
            ].join(",");
        });

        const csv = [
            headers.map(escapeCSV).join(","),
            ...rows
        ].join("\r\n");

        // Create a downloadable file

        const blob = new Blob(
            ["\uFEFF", csv],
            { type: "text/csv;charset=utf-8;" }
        );

        const url = URL.createObjectURL(blob);

        const link = document.createElement("a");

        const today = new Date()
            .toISOString()
            .slice(0, 10);

        link.href = url;

        link.download =
            `fintrack-transactions-${today}.csv`;

        document.body.appendChild(link);

        link.click();

        link.remove();

        setTimeout(
            () => URL.revokeObjectURL(url),
            1000
        );

        showSettingsMessage(
            "export-message",
            "CSV download requested.",
            "positive"
        );

    } catch (error) {

        showSettingsMessage(
            "export-message",
            error.message,
            "negative"
        );

    } finally {

        button.disabled = false;
    }
}


// ============================================
// INITIALIZATION
// ============================================

byId("category-form").addEventListener(
    "submit",
    handleCategorySubmit
);

byId("export-transactions").addEventListener(
    "click",
    exportTransactions
);


async function initializeSettings() {

    try {

        await loadCategories();

        byId("save-category").disabled = false;

    } catch (error) {

        showSettingsMessage(
            "category-message",
            "Unable to load categories: " + error.message,
            "negative"
        );
    }
}


initializeSettings();
