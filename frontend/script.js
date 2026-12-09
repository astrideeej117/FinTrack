
// Temporary transaction data

const transactions = [
    {
        transaction_id: 1,
        description: "Monthly Salary",
        category: "Salary",
        type: "income",
        amount_cents: 450000,
        transaction_date: "2026-12-08"
    },
    {
        transaction_id: 2,
        description: "Apartment Rent",
        category: "Housing",
        type: "expense",
        amount_cents: 180000,
        transaction_date: "2026-12-08"
    },
    {
        transaction_id: 3,
        description: "Groceries",
        category: "Groceries",
        type: "expense",
        amount_cents: 8550,
        transaction_date: "2026-12-08"
    },
    {
        transaction_id: 4,
        description: "TTC Pass",
        category: "Transportation",
        type: "expense",
        amount_cents: 10000,
        transaction_date: "2026-12-08"
    },
    {
        transaction_id: 5,
        description: "Freelance Project",
        category: "Freelancing",
        type: "income",
        amount_cents: 40000,
        transaction_date: "2026-12-08"
    },
    {
        transaction_id: 6,
        description: "Friend's Birthday Gift",
        category: "Shopping",
        type: "expense",
        amount_cents: 20000,
        transaction_date: "2025-12-18"
    }
];

let nextTransactionId = transactions.reduce(
    (maxId, transaction) =>
        Math.max(maxId, transaction.transaction_id),
    0
) + 1;

const categoryTypes = {
    Salary: "income",
    Freelancing: "income",
    Housing: "expense",
    Groceries: "expense",
    Transportation: "expense",
    Entertainment: "expense",
    Utilities: "expense",
    Shopping: "expense",
    Other: "expense"
};

let editingTransactionId = null;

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


// Handle creating and updating transactions

const transactionForm =
    document.getElementById("transaction-form");

transactionForm.addEventListener("submit", function (event) {

    event.preventDefault();

    const description =
        document.getElementById("description").value.trim();

    const category =
        document.getElementById("category").value;

    const amount =
        document.getElementById("amount").value.trim();

    const date =
        document.getElementById("date").value;

    const message =
        document.getElementById("form-message");

    // Input validation

    const validAmount =
        /^\d{1,7}(\.\d{1,2})?$/.test(amount);

    const validCategory =
        Object.hasOwn(categoryTypes, category);

    if (!description || !validCategory || !date || !validAmount) {

        message.textContent =
            "Please enter valid transaction details.";

        message.className = "negative";

        return;
    }

    // Convert dollars into integer cents

    const [dollars, decimals = ""] = amount.split(".");

    const amountCents =
        Number(dollars) * 100
        + Number(decimals.padEnd(2, "0"));

    if (amountCents <= 0) {

        message.textContent =
            "Amount must be greater than zero.";

        message.className = "negative";

        return;
    }

    // Determine whether we are adding or editing

    let successMessage;

    if (editingTransactionId === null) {

        // CREATE

        transactions.push({
            transaction_id: nextTransactionId++,
            description: description,
            category: category,
            type: categoryTypes[category],
            amount_cents: amountCents,
            transaction_date: date
        });

        successMessage = "Transaction added successfully.";

    } else {

        // UPDATE

        const transaction = transactions.find(
            item =>
                item.transaction_id === editingTransactionId
        );

        if (!transaction) {
            message.textContent = "Transaction not found.";
            message.className = "negative";
            return;
        }

        transaction.description = description;
        transaction.category = category;
        transaction.type = categoryTypes[category];
        transaction.amount_cents = amountCents;
        transaction.transaction_date = date;

        successMessage = "Transaction updated successfully.";
    }

    resetTransactionForm();

    updateDashboard();
    renderTransactions();

    message.textContent = successMessage;
    message.className = "positive";

});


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
            || transaction.category === selectedCategory;

        return matchesSearch
            && matchesType
            && matchesCategory;
    });
}


// Delete an existing transaction

function deleteTransaction(transactionId) {

    const index = transactions.findIndex(
        transaction =>
            transaction.transaction_id === transactionId
    );

    if (index === -1) {
        return;
    }

    const transaction = transactions[index];

    const confirmed = window.confirm(
        `Delete "${transaction.description}"?`
    );

    if (!confirmed) {
        return;
    }

    transactions.splice(index, 1);

    if (editingTransactionId === transactionId) {
        resetTransactionForm();
    }

    updateDashboard();
    renderTransactions();
}

// Load an existing transaction into the form

function startEditing(transactionId) {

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
        transaction.category;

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


// Populate the category filter

const categoryFilter =
    document.getElementById("filter-category");

for (const category of Object.keys(categoryTypes)) {

    const option = document.createElement("option");

    option.value = category;
    option.textContent = category;

    categoryFilter.appendChild(option);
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


// Initialize the application

updateDashboard();
renderTransactions();
