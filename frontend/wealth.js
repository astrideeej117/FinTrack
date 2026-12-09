// FinTrack — Savings goals and investment simulator
// Requires shared.js (apiRequest and formatCurrency) and wealth.html.
(() => {
    "use strict";

    const el = id => document.getElementById(id);
    let goals = [];
    let editingGoalId = null;
    let ready = false;
    let busy = false;

    function node(tag, className = "", text = "") {
        const element = document.createElement(tag);
        element.className = className;
        element.textContent = text;
        return element;
    }

    function button(text, className, onClick) {
        const b = node("button", className, text);
        b.type = "button";
        b.addEventListener("click", onClick);
        return b;
    }

    function todayDate() {
        const date = new Date();
        return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
    }

    function toCents(value) {
        const text = String(value).trim();
        if (!/^\d{1,7}(\.\d{1,2})?$/.test(text)) {
            throw new Error("Enter a valid amount with up to two decimal places.");
        }
        const [dollars, decimals = ""] = text.split(".");
        const cents = Number(dollars) * 100 + Number(decimals.padEnd(2, "0"));
        if (cents <= 0 || cents > 999999999) {
            throw new Error("Amount must be between $0.01 and $9,999,999.99.");
        }
        return cents;
    }

    function message(text, kind = "") {
        el("wealth-message").textContent = text;
        el("wealth-message").className = kind;
    }

    function syncControls() {
        document.querySelectorAll("#goal-form input, #goal-form button, #goal-list button")
            .forEach(control => control.disabled = !ready || busy);
        document.querySelectorAll("#contribution-form input, #contribution-form select, #contribution-form button")
            .forEach(control => control.disabled = !ready || busy || !goals.length);
    }

    // Count calendar months including the current month and target month.
    function monthlyRequired(goal) {
        const remaining = Math.max(0, goal.target_cents - goal.saved_cents);
        if (!remaining) return 0;
        if (goal.deadline < todayDate()) return null;
        const today = new Date();
        const [year, month] = goal.deadline.split("-").map(Number);
        const months = Math.max(1, (year - today.getFullYear()) * 12 + month - today.getMonth());
        return Math.ceil(remaining / months);
    }

    function resetGoalForm() {
        editingGoalId = null;
        el("goal-form").reset();
        el("goal-form-title").textContent = "Create a Savings Goal";
        el("cancel-goal-edit").hidden = true;
    }

    function startGoalEdit(goal) {
        if (busy || !ready) return;
        editingGoalId = goal.goal_id;
        el("goal-name").value = goal.name;
        el("goal-target").value = (goal.target_cents / 100).toFixed(2);
        el("goal-deadline").value = goal.deadline;
        el("goal-form-title").textContent = "Edit Savings Goal";
        el("cancel-goal-edit").hidden = false;
        el("goal-form").scrollIntoView({ behavior: "smooth" });
        el("goal-name").focus();
    }

    function renderGoals() {
        const list = el("goal-list");
        const select = el("contribution-goal");
        const previous = select.value;
        list.replaceChildren();
        select.replaceChildren(new Option("Select goal", ""));
        let totalSaved = 0;
        let totalTarget = 0;

        for (const goal of goals) {
            totalSaved += goal.saved_cents;
            totalTarget += goal.target_cents;
            select.appendChild(new Option(goal.name, String(goal.goal_id)));
            const remaining = Math.max(0, goal.target_cents - goal.saved_cents);
            const percentage = goal.saved_cents / goal.target_cents * 100;
            const card = node("article", "goal-card");
            const progress = node("div", "goal-progress");
            const fill = node("div", "goal-progress-fill");
            fill.style.width = `${Math.min(100, percentage)}%`;
            progress.setAttribute("role", "progressbar");
            progress.setAttribute("aria-label", goal.name + " savings progress");
            progress.setAttribute("aria-valuemin", "0");
            progress.setAttribute("aria-valuemax", "100");
            progress.setAttribute("aria-valuenow", String(Math.min(100, percentage)));
            progress.appendChild(fill);
            const monthly = monthlyRequired(goal);
            const status = remaining === 0 ? "Goal achieved!" : formatCurrency(remaining) + " left to save";
            const actions = node("div", "goal-actions");
            actions.append(
                button("Edit Goal", "edit-button", () => startGoalEdit(goal)),
                button("+ Contribution", "edit-button", () => {
                    select.value = String(goal.goal_id);
                    el("contribution-form").scrollIntoView({ behavior: "smooth" });
                    el("contribution-amount").focus();
                }),
                button("Delete", "delete-button", () => {
                    if (!window.confirm(`Delete "${goal.name}" and all its contributions?`)) return;
                    mutate(() => apiRequest(`/goals/${goal.goal_id}`, "DELETE"), "Savings goal deleted.", () => {
                        if (editingGoalId === goal.goal_id) resetGoalForm();
                    });
                })
            );
            const contributions = goal.contributions || [];
            const history = node("details", "goal-history");
            history.appendChild(node("summary", "", `Contribution history (${contributions.length})`));
            for (const contribution of contributions) {
                const row = node("div", "contribution-row");
                row.append(
                    node("span", "", contribution.contribution_date),
                    node("strong", "positive", "+" + formatCurrency(contribution.amount_cents)),
                    button("Remove", "delete-button", () => {
                        if (!window.confirm("Remove this contribution?")) return;
                        mutate(() => apiRequest(`/goals/${goal.goal_id}/contributions/${contribution.contribution_id}`, "DELETE"), "Contribution removed.");
                    })
                );
                history.appendChild(row);
            }
            card.append(
                node("h3", "", goal.name),
                node("p", "goal-balance", formatCurrency(goal.saved_cents)),
                node("p", "goal-target", "Target: " + formatCurrency(goal.target_cents)),
                node("p", "goal-deadline", "Target date: " + goal.deadline),
                progress,
                node("p", remaining === 0 ? "positive" : "", `${status} · ${percentage.toFixed(1)}% complete`),
                node("p", "goal-monthly", monthly === null ? "Deadline has passed." : "Required per month: " + formatCurrency(monthly)),
                actions,
                history
            );
            list.appendChild(card);
        }
        if (!goals.length) list.textContent = "No savings goals yet. Create your first goal below.";
        if (goals.some(goal => String(goal.goal_id) === previous)) select.value = previous;
        el("total-saved").textContent = formatCurrency(totalSaved);
        el("total-target").textContent = formatCurrency(totalTarget);
        el("savings-progress").textContent = (totalTarget ? totalSaved / totalTarget * 100 : 0).toFixed(1) + "%";
        syncControls();
    }

    async function loadGoals() {
        const data = await apiRequest("/goals");
        if (!Array.isArray(data)) throw new Error("Unexpected savings API response.");
        goals = data;
        ready = true;
        renderGoals();
    }

    async function mutate(action, success, afterSave) {
        if (!ready || busy) return;
        busy = true;
        syncControls();
        message("Saving changes...");
        let saved = false;
        try {
            await action();
            saved = true;
            if (afterSave) afterSave();
            await loadGoals();
            message(success, "positive");
        } catch (error) {
            if (saved) ready = false;
            message(saved ? "Change saved, but refresh failed. Reload the page." : error.message, "negative");
            console.error(error);
        } finally {
            busy = false;
            syncControls();
        }
    }

    async function handleGoalSubmit(event) {
        event.preventDefault();
        if (!ready || busy) return;
        try {
            const name = el("goal-name").value.trim();
            const deadline = el("goal-deadline").value;
            if (!name || !deadline) throw new Error("Enter a goal name and target date.");
            const data = { name, target_cents: toCents(el("goal-target").value), deadline };
            const editing = editingGoalId !== null;
            const path = editing ? `/goals/${editingGoalId}` : "/goals";
            await mutate(() => apiRequest(path, editing ? "PUT" : "POST", data), editing ? "Savings goal updated." : "Savings goal created.", resetGoalForm);
        } catch (error) {
            message(error.message, "negative");
        }
    }

    async function handleContributionSubmit(event) {
        event.preventDefault();
        if (!ready || busy) return;
        try {
            const id = Number(el("contribution-goal").value);
            if (!goals.some(goal => goal.goal_id === id)) throw new Error("Select a savings goal.");
            const contribution_date = el("contribution-date").value;
            if (!contribution_date) throw new Error("Enter a contribution date.");
            const data = { amount_cents: toCents(el("contribution-amount").value), contribution_date };
            await mutate(() => apiRequest(`/goals/${id}/contributions`, "POST", data), "Contribution added.", () => {
                el("contribution-amount").value = "";
                el("contribution-date").value = todayDate();
            });
        } catch (error) {
            message(error.message, "negative");
        }
    }

    // Investment projection: nominal annual rate, monthly compounding,
    // contributions at the end of each month. No taxes, fees or inflation.
    function futureValue(principal, monthly, annualReturn, years) {
        const r = annualReturn / 1200;
        const n = years * 12;
        if (!r) return principal + monthly * n;
        const growthMinusOne = Math.expm1(n * Math.log1p(r));
        return principal * (1 + growthMinusOne) + monthly * growthMinusOne / r;
    }

    function svgNode(tag, attributes, text = "") {
        const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
        for (const [key, value] of Object.entries(attributes)) element.setAttribute(key, String(value));
        element.textContent = text;
        return element;
    }

    function renderInvestmentChart(data) {
        const chart = el("investment-chart");
        chart.replaceChildren();
        const left = 75, right = 620, top = 42, bottom = 245;
        const max = Math.max(1, ...data.flatMap(d => [d.value, d.invested]));
        const years = data.length - 1;
        const x = year => left + year / Math.max(1, years) * (right - left);
        const y = amount => bottom - amount / max * (bottom - top);
        const axisFormat = new Intl.NumberFormat("en-CA", { style: "currency", currency: "CAD", notation: "compact", maximumFractionDigits: 1 });
        for (let i = 0; i <= 4; i++) {
            const amount = max * i / 4;
            chart.append(
                svgNode("line", { x1: left, x2: right, y1: y(amount), y2: y(amount), stroke: "#dce3dd" }),
                svgNode("text", { x: left - 9, y: y(amount) + 4, "text-anchor": "end", "font-size": 11, fill: "#64748b" }, axisFormat.format(amount))
            );
        }
        for (const [key, color, dash] of [["value", "#326451", "none"], ["invested", "#9aabbe", "6 4"]]) {
            chart.appendChild(svgNode("polyline", { points: data.map(d => `${x(d.year)},${y(d[key])}`).join(" "), fill: "none", stroke: color, "stroke-width": 2.5, "stroke-dasharray": dash, "stroke-linejoin": "round" }));
        }
        const step = Math.max(1, Math.ceil(years / 6));
        const labels = new Set([0, years]);
        for (let year = 0; year <= years; year += step) if (years - year >= step / 2) labels.add(year);
        for (const year of [...labels].sort((a, b) => a - b)) {
            chart.appendChild(svgNode("text", { x: x(year), y: 268, "text-anchor": "middle", "font-size": 11, fill: "#64748b" }, `Y${year}`));
        }
        for (const [pos, color, label] of [[75, "#326451", "Projected value"], [260, "#9aabbe", "Total contributions"]]) {
            chart.append(
                svgNode("line", { x1: pos, x2: pos + 20, y1: 15, y2: 15, stroke: color, "stroke-width": 3 }),
                svgNode("text", { x: pos + 26, y: 19, "font-size": 12, fill: "#64748b" }, label)
            );
        }
    }

    function updateInvestmentSimulation() {
        if (!el("investment-form").checkValidity()) return;
        const principal = Number(el("initial-investment").value);
        const monthly = Number(el("monthly-investment").value);
        const annualReturn = Number(el("annual-return").value);
        const years = Number(el("investment-years").value);
        if (![principal, monthly, annualReturn, years].every(Number.isFinite) || !Number.isInteger(years) || years < 1 || years > 50) return;
        const value = futureValue(principal, monthly, annualReturn, years);
        const invested = principal + monthly * years * 12;
        const money = dollars => formatCurrency(Math.round(dollars * 100));
        el("future-value").textContent = money(value);
        el("total-invested").textContent = money(invested);
        el("investment-profit").textContent = money(value - invested);
        renderInvestmentChart(Array.from({ length: years + 1 }, (_, year) => ({ year, value: futureValue(principal, monthly, annualReturn, year), invested: principal + monthly * year * 12 })));
    }

    // Start the two modules independently, so a savings API failure does
    // not prevent the investment simulator from working.
    function initializeInvestment() {
        el("investment-form").addEventListener("submit", event => {
            event.preventDefault();
            updateInvestmentSimulation();
        });
        updateInvestmentSimulation();
    }

    async function initializeSavings() {
        el("goal-form").addEventListener("submit", handleGoalSubmit);
        el("contribution-form").addEventListener("submit", handleContributionSubmit);
        el("cancel-goal-edit").addEventListener("click", resetGoalForm);
        el("contribution-date").value = todayDate();
        syncControls();
        message("Loading savings goals...");
        try {
            await loadGoals();
            message("");
        } catch (error) {
            ready = false;
            message("Unable to load savings goals: " + error.message, "negative");
            console.error(error);
        } finally {
            syncControls();
        }
    }

    function initializeWealthPage() {
        try { initializeInvestment(); } catch (error) { console.error("Investment initialization:", error); }
        initializeSavings().catch(error => console.error("Savings initialization:", error));
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", initializeWealthPage, { once: true });
    } else {
        initializeWealthPage();
    }
})();