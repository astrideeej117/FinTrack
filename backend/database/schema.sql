-- FinTrack relational database schema

CREATE TABLE IF NOT EXISTS categories (
    category_id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    type TEXT NOT NULL
        CHECK (type IN ('income', 'expense')),

    UNIQUE (name, type)
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id INTEGER PRIMARY KEY,
    category_id INTEGER NOT NULL,
    amount_cents INTEGER NOT NULL
        CHECK (
            typeof(amount_cents) = 'integer'
            AND amount_cents > 0
        ),
    description TEXT,
    transaction_date TEXT NOT NULL,

    FOREIGN KEY (category_id)
        REFERENCES categories(category_id)
);