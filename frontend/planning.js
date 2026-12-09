
// ============================================
// FINANCIAL PLANNING
// Ontario, Canada — 2026
// ============================================

(() => {

    const el = id => document.getElementById(id);

    const money = dollars =>
        formatCurrency(Math.round(dollars * 100));

    const number = id => Number(el(id).value);


    // ========================================
    // 2026 TAX CONFIGURATION
    // ========================================

    const FEDERAL_BRACKETS = [
        [58523, 0.14],
        [117045, 0.205],
        [181440, 0.26],
        [258482, 0.29],
        [Infinity, 0.33]
    ];

    const ONTARIO_BRACKETS = [
        [53891, 0.0505],
        [107785, 0.0915],
        [150000, 0.1116],
        [220000, 0.1216],
        [Infinity, 0.1316]
    ];


    // Calculate progressive income tax

    function progressiveTax(income, brackets) {

        let tax = 0;
        let previousLimit = 0;

        for (const [limit, rate] of brackets) {

            const taxable = Math.max(
                0,
                Math.min(income, limit) - previousLimit
            );

            tax += taxable * rate;

            if (income <= limit) break;

            previousLimit = limit;
        }

        return tax;
    }


    // Ontario Health Premium

    function healthPremium(income) {

        if (income <= 20000) return 0;

        if (income <= 36000) {
            return Math.min(
                300, (income - 20000) * 0.06
            );
        }

        if (income <= 48000) {
            return Math.min(
                450, 300 + (income - 36000) * 0.06
            );
        }

        if (income <= 72000) {
            return Math.min(
                600, 450 + (income - 48000) * 0.25
            );
        }

        if (income <= 200000) {
            return Math.min(
                750, 600 + (income - 72000) * 0.25
            );
        }

        return Math.min(
            900, 750 + (income - 200000) * 0.25
        );
    }


    // Federal basic personal amount

    function federalPersonalAmount(income) {

        if (income <= 181440) return 16452;

        if (income >= 258482) return 14829;

        return 16452 -
            (income - 181440) * (1623 / 77042);
    }


    // ========================================
    // SALARY CALCULATOR
    // ========================================

    function calculateSalary(salary) {

        // CPP contributions

        const pensionable = Math.max(
            0, Math.min(salary, 74600) - 3500
        );

        const baseCPP = pensionable * 0.0495;

        const enhancedCPP = pensionable * 0.01;

        const cpp2 = Math.max(
            0, Math.min(salary, 85000) - 74600
        ) * 0.04;

        const cpp =
            baseCPP + enhancedCPP + cpp2;


        // Employment Insurance

        const ei = Math.min(
            salary, 68900
        ) * 0.0163;


        // Enhanced CPP is tax-deductible

        const taxableIncome = Math.max(
            0, salary - enhancedCPP - cpp2
        );


        // Federal tax

        const federalCredits =
            federalPersonalAmount(taxableIncome)
            + Math.min(salary, 1501)
            + baseCPP
            + ei;

        const federalTax = Math.max(
            0,
            progressiveTax(
                taxableIncome,
                FEDERAL_BRACKETS
            ) - federalCredits * 0.14
        );


        // Ontario tax

        const ontarioCredits =
            12989 + baseCPP + ei;

        const provincialBaseTax = Math.max(
            0,
            progressiveTax(
                taxableIncome,
                ONTARIO_BRACKETS
            ) - ontarioCredits * 0.0505
        );


        // Ontario surtax

        const surtax =
            Math.max(0, provincialBaseTax - 5818) * 0.20
            + Math.max(0, provincialBaseTax - 7446) * 0.36;

        const provincialBeforeReduction =
            provincialBaseTax + surtax;


        // Ontario basic tax reduction

        const taxReduction = Math.max(
            0,
            Math.min(
                provincialBeforeReduction,
                600 - provincialBeforeReduction
            )
        );

        const ontarioTax =
            provincialBeforeReduction - taxReduction;

        const premium = healthPremium(taxableIncome);


        // Total deductions

        const deductions =
            federalTax
            + ontarioTax
            + premium
            + cpp
            + ei;

        const annualNet = salary - deductions;

        return {
            salary,
            federalTax,
            ontarioTax,
            premium,
            cpp,
            ei,
            deductions,
            annualNet,
            monthlyNet: annualNet / 12
        };
    }


    // Display tax breakdown

    function renderTaxBreakdown(result) {

        const container = el("tax-breakdown");

        container.replaceChildren();

        const rows = [
            ["Federal Income Tax", result.federalTax],
            ["Ontario Income Tax", result.ontarioTax],
            ["Ontario Health Premium", result.premium],
            ["CPP Contributions", result.cpp],
            ["EI Premiums", result.ei],
            ["Total Annual Deductions", result.deductions]
        ];

        for (const [label, amount] of rows) {

            const row = document.createElement("div");
            row.className = "planning-row";

            const name = document.createElement("span");
            name.textContent = label;

            const value = document.createElement("strong");
            value.textContent = money(amount);
            value.className = "negative";

            row.append(name, value);
            container.appendChild(row);
        }
    }


    function updateSalary() {

        if (!el("tax-form").checkValidity()) return;

        const salary = number("annual-salary");

        const result = calculateSalary(salary);

        el("salary-gross").textContent =
            money(salary / 12);

        el("salary-net").textContent =
            money(result.monthlyNet);

        el("salary-annual-net").textContent =
            money(result.annualNet);

        el("salary-rate").textContent =
            (result.deductions / salary * 100)
                .toFixed(2) + "%";

        renderTaxBreakdown(result);


        // Connect salary to affordability calculator

        el("housing-income").value =
            result.monthlyNet.toFixed(2);

        updateHousing();
    }


    // ========================================
    // RENTAL AFFORDABILITY
    // ========================================

    function updateHousing() {

        if (!el("housing-form").checkValidity()) return;

        const income = number("housing-income");
        const rent = number("housing-rent");
        const groceries = number("housing-groceries");
        const transportation = number("housing-transport");
        const bills = number("housing-bills");
        const other = number("housing-other");
        const savings = number("housing-savings");

        const otherExpenses =
            groceries + transportation + bills + other;

        const expenses = rent + otherExpenses;

        const remaining =
            income - expenses - savings;

        const maximumRent = Math.max(
            0, income - otherExpenses - savings
        );

        const rentRatio = rent / income * 100;

        el("housing-expenses").textContent =
            money(expenses);

        el("housing-ratio").textContent =
            rentRatio.toFixed(1) + "%";

        el("housing-max").textContent =
            money(maximumRent);


        const remainingElement = el("housing-remaining");

        remainingElement.textContent =
            money(remaining);

        remainingElement.classList.toggle(
            "positive", remaining >= 0
        );

        remainingElement.classList.toggle(
            "negative", remaining < 0
        );


        // Display affordability assessment

        const message = el("housing-message");

        if (remaining < 0) {

            message.textContent =
                "Your planned expenses and savings exceed " +
                "your income by " +
                money(Math.abs(remaining)) + " per month.";

            message.className = "negative";

        } else if (remaining < income * 0.10) {

            message.textContent =
                "Your budget balances, but your remaining " +
                "financial cushion is relatively small.";

            message.className = "";

        } else {

            message.textContent =
                "Your planned expenses and savings fit " +
                "within your estimated monthly income.";

            message.className = "positive";
        }
    }


    // ========================================
    // EVENT LISTENERS
    // ========================================

    el("tax-form").addEventListener("submit", event => {

        event.preventDefault();
        updateSalary();

    });

    el("housing-form").addEventListener("submit", event => {

        event.preventDefault();
        updateHousing();

    });


    // Initialize both calculators

    updateSalary();

})();
