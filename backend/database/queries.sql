-- Retrieve transactions with category information

SELECT
    t.transaction_id,
    t.description,
    c.name AS category,
    c.type,
    t.amount_cents,
    t.transaction_date
FROM transactions AS t
JOIN categories AS c
ON t.category_id = c.category_id
ORDER BY t.transaction_date DESC;

-- Calculate total income

SELECT
    COALESCE(SUM(t.amount_cents), 0)
    AS total_income_cents
FROM transactions AS t
JOIN categories AS c
ON t.category_id = c.category_id
WHERE c.type = 'income';

-- Calculate total expenses

SELECT
    COALESCE(SUM(t.amount_cents), 0)
    AS total_expenses_cents
FROM transactions AS t
JOIN categories AS c
ON t.category_id = c.category_id
WHERE c.type = 'expense';

-- Calculate net cash flow

SELECT
    COALESCE(SUM(
        CASE
            WHEN c.type = 'income'
            THEN t.amount_cents
            ELSE -t.amount_cents
        END
    ), 0) AS net_cash_flow_cents
FROM transactions AS t
JOIN categories AS c
ON t.category_id = c.category_id;

-- Calculate spending by category

SELECT
    c.name AS category,
    SUM(t.amount_cents) AS total_cents
FROM transactions AS t
JOIN categories AS c
ON t.category_id = c.category_id
WHERE c.type = 'expense'
GROUP BY c.category_id, c.name
ORDER BY total_cents DESC;

-- Calculate dashboard statistics

SELECT
    COALESCE(SUM(
        CASE
            WHEN c.type = 'income'
            THEN t.amount_cents
            ELSE 0
        END
    ), 0) AS total_income_cents,

    COALESCE(SUM(
        CASE
            WHEN c.type = 'expense'
            THEN t.amount_cents
            ELSE 0
        END
    ), 0) AS total_expenses_cents,

    COALESCE(SUM(
        CASE
            WHEN c.type = 'income'
            THEN t.amount_cents
            ELSE -t.amount_cents
        END
    ), 0) AS net_cash_flow_cents

FROM transactions AS t
JOIN categories AS c
ON t.category_id = c.category_id;

-- Calculate savings rate

WITH financial_summary AS (
    SELECT
        COALESCE(SUM(
            CASE
                WHEN c.type = 'income'
                THEN t.amount_cents
                ELSE 0
            END
        ), 0) AS income,

        COALESCE(SUM(
            CASE
                WHEN c.type = 'expense'
                THEN t.amount_cents
                ELSE 0
            END
        ), 0) AS expenses

    FROM transactions AS t
    JOIN categories AS c
    ON t.category_id = c.category_id
)

SELECT
    ROUND(
        (income - expenses) * 100.0
        / NULLIF(income, 0), 2
    ) AS savings_rate
FROM financial_summary;

