// ============================================
// BUDGET MANAGEMENT
// ============================================
let transactions = [];
let categories = [];

let budgets = [];
let budgetReady = false;
let budgetBusy = false;

// Calculate spending for a category and month

function calculateBudgetSpending(categoryId, month) {

    return transactions
        .filter(transaction =>
            transaction.type === "expense" &&
            transaction.category_id === categoryId &&
            transaction.transaction_date.slice(0, 7) === month
        )
        .reduce(
            (sum, transaction) =>
                sum + transaction.amount_cents,
            0
        );
}


// Enable or disable budget controls

function setBudgetControls() {

    document.getElementById("budget-month")
        .disabled = budgetBusy;

    document.querySelectorAll(
        "#budget-form input, #budget-form select, " +
        "#budget-form button, .budget-actions button"
    ).forEach(control => {

        control.disabled = budgetBusy || !budgetReady;

    });
}


// Display feedback messages

function showBudgetMessage(message, className = "") {

    const element =
        document.getElementById("budget-message");

    element.textContent = message;
    element.className = className;
}


// Retrieve budgets from the database

async function loadBudgets() {

    if (budgetBusy) return;

    const month =
        document.getElementById("budget-month").value;

    budgetReady = false;
    budgets = [];

    document.getElementById("budget-form").reset();

    document.getElementById("budget-list")
        .replaceChildren();

    for (const id of [
        "budget-total",
        "budget-spent",
        "budget-remaining"
    ]) {
        document.getElementById(id).textContent = "—";
    }

    if (!month) {

        showBudgetMessage("Please select a month.");
        setBudgetControls();
        return;
    }

    budgetBusy = true;
    setBudgetControls();

    showBudgetMessage("Loading budgets...");

    try {

        budgets = await apiRequest(
            `/budgets?month=${encodeURIComponent(month)}`
        );

        budgetReady = true;

        renderBudgets();

        showBudgetMessage("");

    } catch (error) {

        showBudgetMessage(error.message, "negative");

        console.error(error);

    } finally {

        budgetBusy = false;
        setBudgetControls();
    }
}


// Render all budget cards

function renderBudgets() {

    if (!budgetReady) return;

    const month =
        document.getElementById("budget-month").value;

    const container =
        document.getElementById("budget-list");

    container.replaceChildren();

    let totalBudget = 0;
    let totalSpent = 0;

    for (const budget of budgets) {

        const spent = calculateBudgetSpending(
            budget.category_id,
            month
        );

        const remaining = budget.limit_cents - spent;

        const percentage =
            spent / budget.limit_cents * 100;

        totalBudget += budget.limit_cents;
        totalSpent += spent;


        // Create the budget card

        const card = document.createElement("article");
        card.className = "budget-card";

        const title = document.createElement("h3");
        title.textContent = budget.category;


        // Display financial amounts

        const amounts = document.createElement("div");
        amounts.className = "budget-amounts";

        const spentLabel = document.createElement("strong");
        spentLabel.textContent = formatCurrency(spent);

        const limitLabel = document.createElement("span");

        limitLabel.textContent =
            "of " + formatCurrency(budget.limit_cents);

        amounts.append(spentLabel, limitLabel);


        // Progress bar

        const progress = document.createElement("progress");

        progress.className = "budget-progress";

        progress.max = budget.limit_cents;

        progress.value = Math.min(
            spent,
            budget.limit_cents
        );

        progress.setAttribute(
            "aria-label",
            budget.category + " budget utilization"
        );

        if (percentage > 100) {

            progress.classList.add("over-budget");

        } else if (percentage >= 80) {

            progress.classList.add("near-limit");
        }


        // Budget status

        const status = document.createElement("p");
        status.className = "budget-status";

        if (remaining < 0) {

            status.textContent =
                formatCurrency(Math.abs(remaining))
                + " over budget";

            status.classList.add("negative");

        } else if (remaining === 0) {

            status.textContent = "Budget limit reached";

        } else {

            status.textContent =
                formatCurrency(remaining)
                + " remaining";

            status.classList.add("positive");
        }

        status.textContent +=
            ` · ${percentage.toFixed(1)}% used`;



        // Edit button

        const editButton = document.createElement("button");

        editButton.type = "button";
        editButton.className = "edit-button";
        editButton.textContent = "Edit";

        editButton.addEventListener("click", () => {

            if (budgetBusy) return;

            document.getElementById("budget-category")
                .value = String(budget.category_id);

            const amount =
                document.getElementById("budget-amount");

            amount.value =
                (budget.limit_cents / 100).toFixed(2);

            document.getElementById("budget-form")
                .scrollIntoView({ behavior: "smooth" });

            amount.focus();
        });


        // Delete button

        const deleteButton =
            document.createElement("button");

        deleteButton.type = "button";
        deleteButton.className = "delete-button";
        deleteButton.textContent = "Delete";

        deleteButton.addEventListener("click", () => {

            removeBudget(budget.category_id);
        });


        // Assemble the card

        const actions = document.createElement("div");
        actions.className = "budget-actions";

        actions.append(editButton, deleteButton);

        card.append(
            title,
            amounts,
            progress,
            status,
            actions
        );

        container.appendChild(card);
    }


    // Empty state

    if (budgets.length === 0) {

        container.textContent =
            "No budgets created for this month.";
    }


    // Update budget summary cards

    document.getElementById("budget-total")
        .textContent = formatCurrency(totalBudget);

    document.getElementById("budget-spent")
        .textContent = formatCurrency(totalSpent);

    const remainingElement =
        document.getElementById("budget-remaining");

    const totalRemaining = totalBudget - totalSpent;

    remainingElement.textContent =
        formatCurrency(totalRemaining);

    remainingElement.classList.toggle(
        "positive",
        totalRemaining >= 0
    );

    remainingElement.classList.toggle(
        "negative",
        totalRemaining < 0
    );

    setBudgetControls();
}


// Create or update a budget

async function handleBudgetSubmit(event) {

    event.preventDefault();

    if (!budgetReady || budgetBusy) return;

    const month =
        document.getElementById("budget-month").value;

    const categoryId = Number(
        document.getElementById("budget-category").value
    );

    const amount =
        document.getElementById("budget-amount")
            .value.trim();

    const validAmount =
        /^\d{1,7}(\.\d{1,2})?$/.test(amount);

    const validCategory = categories.some(
        category =>
            category.category_id === categoryId &&
            category.type === "expense"
    );

    if (!month || !validCategory || !validAmount) {

        showBudgetMessage(
            "Please enter valid budget details.",
            "negative"
        );

        return;
    }

     // Convert dollars to integer cents

    const [dollars, decimals = ""] = amount.split(".");

    const limitCents =
        Number(dollars) * 100 +
        Number(decimals.padEnd(2, "0"));

    if (limitCents <= 0) {

        showBudgetMessage(
            "Budget must be greater than zero.",
            "negative"
        );

        return;
    }


    // Save through the API

    budgetBusy = true;
    setBudgetControls();

    showBudgetMessage("Saving budget...");

    try {

        const savedBudget = await apiRequest(
            `/budgets/${month}/${categoryId}`,
            "PUT",
            { limit_cents: limitCents }
        );

        const index = budgets.findIndex(
            budget => budget.category_id === categoryId
        );

        if (index === -1) {

            budgets.push(savedBudget);

        } else {

            budgets[index] = savedBudget;
        }

        document.getElementById("budget-form").reset();

        renderBudgets();

        showBudgetMessage(
            "Budget saved successfully.",
            "positive"
        );

    } catch (error) {

        showBudgetMessage(error.message, "negative");

        console.error(error);

    } finally {

        budgetBusy = false;
        setBudgetControls();
    }
}


// Delete a budget

async function removeBudget(categoryId) {

    if (!budgetReady || budgetBusy) return;

    const month =
        document.getElementById("budget-month").value;

    const budget = budgets.find(
        item => item.category_id === categoryId
    );

    if (!budget) return;

    const confirmed = window.confirm(
        `Delete the ${budget.category} budget?`
    );

    if (!confirmed) return;

    budgetBusy = true;
    setBudgetControls();

    try {

        await apiRequest(
            `/budgets/${month}/${categoryId}`,
            "DELETE"
        );

        budgets = budgets.filter(
            item => item.category_id !== categoryId
        );

        renderBudgets();

        showBudgetMessage(
            "Budget deleted successfully.",
            "positive"
        );

    } catch (error) {

        showBudgetMessage(error.message, "negative");

        console.error(error);

    } finally {

        budgetBusy = false;
        setBudgetControls();
    }
}


async function initializeBudgets() {

    const categorySelect =
        document.getElementById("budget-category");

    categorySelect.replaceChildren(
        new Option("Select category", "")
    );

    for (const category of categories) {

        if (category.type === "expense") {

            categorySelect.appendChild(
                new Option(
                    category.name,
                    String(category.category_id)
                )
            );
        }
    }

    const today = new Date();

    const year = today.getFullYear();

    const month = String(
        today.getMonth() + 1
    ).padStart(2, "0");

    document.getElementById("budget-month").value =
        `${year}-${month}`;

    document.getElementById("budget-month")
        .addEventListener("change", loadBudgets);

    document.getElementById("budget-form")
        .addEventListener("submit", handleBudgetSubmit);

    await loadBudgets();
}


async function initializeBudgetPage() {

    showBudgetMessage("Connecting to database...");

    try {

        const [categoryData, transactionData] =
            await Promise.all([
                apiRequest("/categories"),
                apiRequest("/transactions")
            ]);

        categories = categoryData;
        transactions = transactionData;

        await initializeBudgets();

    } catch (error) {

        budgetReady = false;

        showBudgetMessage(
            "Unable to load budgets: " + error.message,
            "negative"
        );

        console.error(error);
    }
}

initializeBudgetPage();

