
-- Enable foreign key constraints

PRAGMA foreign_keys = ON;

-- Monthly category budgets

CREATE TABLE IF NOT EXISTS budgets (

    budget_id INTEGER PRIMARY KEY,

    category_id INTEGER NOT NULL,

    budget_month TEXT NOT NULL
        CHECK (
            budget_month GLOB
                '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
            AND substr(budget_month, 6, 2)
                BETWEEN '01' AND '12'
            AND substr(budget_month, 1, 4) <> '0000'
        ),

    limit_cents INTEGER NOT NULL
        CHECK (
            typeof(limit_cents) = 'integer'
            AND limit_cents > 0
            AND limit_cents <= 999999999
        ),

    FOREIGN KEY (category_id)
        REFERENCES categories(category_id),

    UNIQUE (category_id, budget_month)

);
