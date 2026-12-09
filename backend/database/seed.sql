-- Initialize default transaction categories

INSERT INTO categories (name, type)
VALUES
    ('Salary', 'income'),
    ('Freelancing', 'income'),
    ('Housing', 'expense'),
    ('Groceries', 'expense'),
    ('Transportation', 'expense'),
    ('Entertainment', 'expense'),
    ('Utilities', 'expense'),
    ('Shopping', 'expense'),
    ('Other', 'expense')
ON CONFLICT (name, type) DO NOTHING;