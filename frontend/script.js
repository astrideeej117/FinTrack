
// Temporary transaction data

let transactions = [];

let nextTransactionId = transactions.reduce(
    (maxId, transaction) =>
        Math.max(maxId, transaction.transaction_id),
    0
) + 1;

let categories = [];

let editingTransactionId = null;

let apiReady = false;

let mutationInProgress = false;


// =========================
// API communication
// =========================

async function apiRequest(endpoint, method = "GET", data = null) {

    const options = {
        method: method,
        headers: {
            "Accept": "application/json"
        }
    };

    if (data !== null) {

        options.headers["Content-Type"] =
            "application/json";

        options.body = JSON.stringify(data);
    }

    const response = await fetch(
        "/api" + endpoint,
        options
    );

    if (!response.ok) {

        const error = await response.json()
            .catch(() => ({}));

        let detail = error.detail;

        if (Array.isArray(detail)) {

            detail = detail.map(
                item => item.msg
            ).join("; ");
        }

        throw new Error(
            detail || `Request failed: ${response.status}`
        );
    }

    if (response.status === 204) {
        return null;
    }

    return await response.json();
}


// Convert integer cents into formatted Canadian dollars

function formatCurrency(amountCents) {
    return new Intl.NumberFormat("en-CA", {
        style: "currency",
        currency: "CAD"
    }).format(amountCents / 100);
}


// Calculate financial statistics

function calculateSummary() {

    let totalIncome = 0;
    let totalExpenses = 0;

    for (const transaction of transactions) {

        if (transaction.type === "income") {
            totalIncome += transaction.amount_cents;
        } else {
            totalExpenses += transaction.amount_cents;
        }

    }

    const netCashFlow = totalIncome - totalExpenses;

    const savingsRate = totalIncome > 0
        ? (netCashFlow / totalIncome) * 100
        : null;

    return {
        totalIncome,
        totalExpenses,
        netCashFlow,
        savingsRate
    };
}


// Update dashboard values

function updateDashboard() {

    const summary = calculateSummary();

    document.getElementById("income").textContent =
        formatCurrency(summary.totalIncome);

    document.getElementById("expenses").textContent =
        formatCurrency(summary.totalExpenses);

    const balanceElement = document.getElementById("balance");

    balanceElement.textContent =
        formatCurrency(summary.netCashFlow);

    balanceElement.classList.toggle(
        "positive",
        summary.netCashFlow >= 0
    );

    balanceElement.classList.toggle(
        "negative",
        summary.netCashFlow < 0
    );

    document.getElementById("savings-rate").textContent =
        summary.savingsRate === null
            ? "N/A"
            : summary.savingsRate.toFixed(2) + "%";

    renderCharts();

}


// Display transactions matching the current filters

function renderTransactions() {

    const tableBody =
        document.getElementById("transaction-list");

    tableBody.replaceChildren();

    const filteredTransactions =
        getFilteredTransactions();

    const sortedTransactions =
        [...filteredTransactions].sort((a, b) =>
            b.transaction_date.localeCompare(a.transaction_date)
            || b.transaction_id - a.transaction_id
        );

    document.getElementById("filter-results").textContent =
        `Showing ${sortedTransactions.length} of `
        + `${transactions.length} transactions`;

    if (sortedTransactions.length === 0) {

        const row = document.createElement("tr");
        const cell = document.createElement("td");

        cell.colSpan = 5;
        cell.className = "empty-state";
        cell.textContent = "No matching transactions found.";

        row.appendChild(cell);
        tableBody.appendChild(row);

        return;
    }

    for (const transaction of sortedTransactions) {

        const row = document.createElement("tr");

        const descriptionCell = document.createElement("td");
        const categoryCell = document.createElement("td");
        const dateCell = document.createElement("td");
        const amountCell = document.createElement("td");
        const actionsCell = document.createElement("td");

        descriptionCell.textContent = transaction.description;
        categoryCell.textContent = transaction.category;
        dateCell.textContent = transaction.transaction_date;

        const sign = transaction.type === "income" ? "+" : "-";

        amountCell.textContent =
            sign + formatCurrency(transaction.amount_cents);

        amountCell.className =
            transaction.type === "income"
                ? "positive"
                : "negative";

        // Create Edit button

        const editButton = document.createElement("button");

        editButton.type = "button";
        editButton.textContent = "Edit";
        editButton.className = "edit-button";

        editButton.addEventListener("click", () => {
            startEditing(transaction.transaction_id);
        });

        // Create Delete button

        const deleteButton = document.createElement("button");

        deleteButton.type = "button";
        deleteButton.textContent = "Delete";
        deleteButton.className = "delete-button";

        deleteButton.addEventListener("click", () => {
            deleteTransaction(transaction.transaction_id);
        });

        // Group the buttons

        const actions = document.createElement("div");

        actions.className = "action-buttons";

        actions.append(editButton, deleteButton);

        actionsCell.appendChild(actions);

        // Build the complete row

        row.append(
            descriptionCell,
            categoryCell,
            dateCell,
            amountCell,
            actionsCell
        );

        tableBody.appendChild(row);
    }
}


// Create and update database transactions

const transactionForm =
    document.getElementById("transaction-form");

transactionForm.addEventListener(
    "submit",
    async function (event) {

        event.preventDefault();

        if (!apiReady || mutationInProgress) {
            return;
        }

        const description =
            document.getElementById("description")
                .value.trim();

        const categoryValue =
            document.getElementById("category").value;

        const amount =
            document.getElementById("amount")
                .value.trim();

        const date =
            document.getElementById("date").value;

        const message =
            document.getElementById("form-message");

        // Validate input

        const validAmount =
            /^\d{1,7}(\.\d{1,2})?$/.test(amount);

        const categoryId = Number(categoryValue);

        const validCategory = categories.some(
            category =>
                category.category_id === categoryId
        );

        if (
            !description ||
            description.length > 150 ||
            !validCategory ||
            !date ||
            !validAmount
        ) {

            message.textContent =
                "Please enter valid transaction details.";

            message.className = "negative";

            return;
        }

        // Convert dollars into integer cents

        const [dollars, decimals = ""] =
            amount.split(".");

        const amountCents =
            Number(dollars) * 100
            + Number(decimals.padEnd(2, "0"));

        if (amountCents <= 0) {

            message.textContent =
                "Amount must be greater than zero.";

            message.className = "negative";

            return;
        }

        // Prepare the request body

        const transactionData = {
            category_id: categoryId,
            description: description,
            amount_cents: amountCents,
            transaction_date: date
        };

        const isEditing =
            editingTransactionId !== null;

        const transactionId = editingTransactionId;

        mutationInProgress = true;

        setFormDisabled(true);

        message.textContent = "Saving transaction...";

        message.className = "";

        try {

            if (isEditing) {

                // UPDATE

                const updatedTransaction =
                    await apiRequest(
                        `/transactions/${transactionId}`,
                        "PUT",
                        transactionData
                    );

                transactions = transactions.map(
                    transaction =>
                        transaction.transaction_id === transactionId
                            ? updatedTransaction
                            : transaction
                );

            } else {

                // CREATE

                const newTransaction =
                    await apiRequest(
                        "/transactions",
                        "POST",
                        transactionData
                    );

                transactions.push(newTransaction);
            }

            resetTransactionForm();

            updateDashboard();

            renderTransactions();

            message.textContent = isEditing
                ? "Transaction updated successfully."
                : "Transaction added successfully.";

            message.className = "positive";

        } catch (error) {

            message.textContent = error.message;

            message.className = "negative";

            console.error(error);

        } finally {

            mutationInProgress = false;

            setFormDisabled(false);
        }
    }
);



// Retrieve transactions matching the selected filters

function getFilteredTransactions() {

    const searchTerm = document
        .getElementById("search-transactions")
        .value.trim().toLowerCase();

    const selectedType =
        document.getElementById("filter-type").value;

    const selectedCategory =
        document.getElementById("filter-category").value;

    return transactions.filter(transaction => {

        const matchesSearch =
            transaction.description
                .toLowerCase()
                .includes(searchTerm)
            ||
            transaction.category
                .toLowerCase()
                .includes(searchTerm);

        const matchesType =
            selectedType === "all"
            || transaction.type === selectedType;

        const matchesCategory =
            selectedCategory === "all"
            || String(transaction.category_id) === selectedCategory;

        return matchesSearch
            && matchesType
            && matchesCategory;
    });
}



// Delete a transaction from the database

async function deleteTransaction(transactionId) {

    if (!apiReady || mutationInProgress) {
        return;
    }

    const transaction = transactions.find(
        item =>
            item.transaction_id === transactionId
    );

    if (!transaction) {
        return;
    }

    const confirmed = window.confirm(
        `Delete "${transaction.description}"?`
    );

    if (!confirmed) {
        return;
    }

    const status =
        document.getElementById("api-status");

    mutationInProgress = true;

    setFormDisabled(true);

    try {

        await apiRequest(
            `/transactions/${transactionId}`,
            "DELETE"
        );

        transactions = transactions.filter(
            item =>
                item.transaction_id !== transactionId
        );

        if (editingTransactionId === transactionId) {
            resetTransactionForm();
        }

        updateDashboard();

        renderTransactions();

        status.textContent =
            "Transaction deleted successfully.";

        status.className = "positive";

    } catch (error) {

        status.textContent =
            "Deletion failed: " + error.message;

        status.className = "negative";

        console.error(error);

    } finally {

        mutationInProgress = false;

        setFormDisabled(false);
    }
}


// Load an existing transaction into the form

function startEditing(transactionId) {
    if (!apiReady || mutationInProgress) {
    return;
    }
    const transaction = transactions.find(
        item => item.transaction_id === transactionId
    );

    if (!transaction) {
        return;
    }

    editingTransactionId = transactionId;

    document.getElementById("description").value =
        transaction.description;

    document.getElementById("category").value =
        String(transaction.category_id);

    document.getElementById("amount").value =
        (transaction.amount_cents / 100).toFixed(2);

    document.getElementById("date").value =
        transaction.transaction_date;

    document.getElementById("form-title").textContent =
        "Edit Transaction";

    document.getElementById("submit-button").textContent =
        "Save Changes";

    document.getElementById("cancel-edit").hidden =
        false;

    document.getElementById("form-message").textContent =
        "";

    document.getElementById("transaction-form")
        .scrollIntoView({ behavior: "smooth" });
}


// Return the form to its default state

function resetTransactionForm() {

    editingTransactionId = null;

    document.getElementById("transaction-form").reset();

    document.getElementById("form-title").textContent =
        "Add Transaction";

    document.getElementById("submit-button").textContent =
        "Add Transaction";

    document.getElementById("cancel-edit").hidden =
        true;

    document.getElementById("form-message").textContent =
        "";
}


// Clear all filters and reset the transaction list
function clearFilters() {

    document.getElementById("search-transactions").value = "";

    document.getElementById("filter-type").value = "all";

    document.getElementById("filter-category").value = "all";

    renderTransactions();
}

// Connect filter events

document.getElementById("search-transactions")
    .addEventListener("input", renderTransactions);

document.getElementById("filter-type")
    .addEventListener("change", renderTransactions);

document.getElementById("filter-category")
    .addEventListener("change", renderTransactions);

document.getElementById("clear-filters")
    .addEventListener("click", clearFilters);


// Cancel editing

document.getElementById("cancel-edit")
    .addEventListener("click", resetTransactionForm);


// Calculate spending by category

function calculateCategorySpending() {

    const spending = new Map();

    for (const transaction of transactions) {

        if (transaction.type === "expense") {

            const currentAmount =
                spending.get(transaction.category) || 0;

            spending.set(
                transaction.category,
                currentAmount + transaction.amount_cents
            );
        }
    }

    return Array.from(spending.entries())
        .sort((a, b) => b[1] - a[1]);
}

// Render spending breakdown

function renderSpendingChart() {

    const spending = calculateCategorySpending();

    const total = spending.reduce(
        (sum, item) => sum + item[1],
        0
    );

    const chart =
        document.getElementById("spending-chart");

    const legend =
        document.getElementById("spending-legend");

    legend.replaceChildren();

    document.getElementById("chart-total").textContent =
        formatCurrency(total);

    if (total === 0) {

        chart.style.background = "var(--border)";
        legend.textContent = "No expenses recorded.";

        return;
    }

    let currentPercentage = 0;

    const segments = [];

    spending.forEach(([category, amount], index) => {

        const percentage = (amount / total) * 100;

        const color =
            chartColors[index % chartColors.length];

        const start = currentPercentage;
        const end = start + percentage;

        segments.push(
            `${color} ${start}% ${end}%`
        );

        currentPercentage = end;

        // Create the legend row

        const row = document.createElement("div");
        row.className = "legend-row";

        const indicator = document.createElement("span");
        indicator.className = "legend-color";
        indicator.style.backgroundColor = color;

        const name = document.createElement("span");
        name.className = "legend-name";
        name.textContent = category;

        const value = document.createElement("strong");
        value.textContent = formatCurrency(amount);

        const percent = document.createElement("span");
        percent.className = "legend-percentage";
        percent.textContent = percentage.toFixed(1) + "%";

        row.append(indicator, name, value, percent);

        legend.appendChild(row);
    });

    chart.style.background =
        `conic-gradient(${segments.join(", ")})`;
}


// Calculate monthly income and expenses

function calculateMonthlyCashFlow() {

    const monthlyData = {};

    for (const transaction of transactions) {

        const month =
            transaction.transaction_date.slice(0, 7);

        if (!monthlyData[month]) {

            monthlyData[month] = {
                income: 0,
                expenses: 0
            };
        }

        if (transaction.type === "income") {

            monthlyData[month].income +=
                transaction.amount_cents;

        } else {

            monthlyData[month].expenses +=
                transaction.amount_cents;
        }
    }

    return Object.entries(monthlyData)
        .sort((a, b) => a[0].localeCompare(b[0]))
        .slice(-6);
}

const chartColors = [
    "#191830",
    "#326451",
    "#9aabbe",
    "#c3d5c9",
    "#b99b79",
    "#79658c",
    "#d4a5a5"
];

// Generate an individual chart bar

function createChartBar(label, amount, maxAmount, className) {

    const wrapper = document.createElement("div");

    const labelRow = document.createElement("div");
    labelRow.className = "bar-label";

    const name = document.createElement("span");
    name.textContent = label;

    const value = document.createElement("span");
    value.textContent = formatCurrency(amount);

    labelRow.append(name, value);

    const track = document.createElement("div");
    track.className = "bar-track";

    const bar = document.createElement("div");

    bar.className = "chart-bar " + className;

    bar.style.width =
        (amount / maxAmount) * 100 + "%";

    track.appendChild(bar);

    wrapper.append(labelRow, track);

    return wrapper;
}


// Populate categories using database records

function populateCategories() {

    const categorySelect =
        document.getElementById("category");

    const categoryFilter =
        document.getElementById("filter-category");

    categorySelect.replaceChildren(
        new Option("Select category", "")
    );

    categoryFilter.replaceChildren(
        new Option("All Categories", "all")
    );

    const incomeGroup =
        document.createElement("optgroup");

    incomeGroup.label = "Income";

    const expenseGroup =
        document.createElement("optgroup");

    expenseGroup.label = "Expenses";

    for (const category of categories) {

        const option = new Option(
            category.name,
            String(category.category_id)
        );

        if (category.type === "income") {

            incomeGroup.appendChild(option);

        } else {

            expenseGroup.appendChild(option);
        }

        categoryFilter.appendChild(
            new Option(
                category.name,
                String(category.category_id)
            )
        );
    }

    categorySelect.append(
        incomeGroup,
        expenseGroup
    );
}

// Render monthly cash flow

function renderMonthlyChart() {

    const monthlyData = calculateMonthlyCashFlow();

    const container =
        document.getElementById("monthly-chart");

    container.replaceChildren();

    if (monthlyData.length === 0) {

        container.textContent = "No transactions recorded.";

        return;
    }

    const maxAmount = Math.max(
        1,
        ...monthlyData.map(([month, data]) =>
            Math.max(data.income, data.expenses)
        )
    );

    for (const [month, data] of monthlyData) {

        const group = document.createElement("div");
        group.className = "month-group";

        const label = document.createElement("p");
        label.className = "month-label";

        const date = new Date(
            month + "-01T00:00:00Z"
        );

        label.textContent =
            new Intl.DateTimeFormat("en-CA", {
                month: "long",
                year: "numeric",
                timeZone: "UTC"
            }).format(date);

        group.appendChild(label);

        group.appendChild(
            createChartBar(
                "Income",
                data.income,
                maxAmount,
                "income-bar"
            )
        );

        group.appendChild(
            createChartBar(
                "Expenses",
                data.expenses,
                maxAmount,
                "expense-bar"
            )
        );

        container.appendChild(group);
    }
}

function renderCharts() {

    renderSpendingChart();

    renderMonthlyChart();
}


// Enable or disable transaction form controls

function setFormDisabled(disabled) {

    const controls = document
        .getElementById("transaction-form")
        .querySelectorAll("input, select, button");

    for (const control of controls) {
        control.disabled = disabled;
    }
}


// Load the application data

async function initializeApp() {

    const status =
        document.getElementById("api-status");

    status.textContent = "Loading financial records...";

    setFormDisabled(true);

    try {

        const [categoryData, transactionData] =
            await Promise.all([
                apiRequest("/categories"),
                apiRequest("/transactions")
            ]);

        categories = categoryData;

        transactions = transactionData;

        populateCategories();

        updateDashboard();

        renderTransactions();

        apiReady = true;

        status.textContent =
            "Connected to database · CAD";

        status.className = "positive";

    } catch (error) {

        status.textContent =
            "Unable to initialize FinTrack. " + error.message;

        status.className = "negative";

        console.error(error);

    } finally {

        setFormDisabled(!apiReady);
    }
}



// Initialize the application

initializeApp();
