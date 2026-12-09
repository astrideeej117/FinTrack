
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS savings_goals (

    goal_id INTEGER PRIMARY KEY,

    name TEXT NOT NULL
        CHECK (length(trim(name)) BETWEEN 1 AND 100),

    target_cents INTEGER NOT NULL
        CHECK (
            typeof(target_cents) = 'integer'
            AND target_cents BETWEEN 1 AND 999999999
        ),

    deadline TEXT NOT NULL,

    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP

);


CREATE TABLE IF NOT EXISTS savings_contributions (

    contribution_id INTEGER PRIMARY KEY,

    goal_id INTEGER NOT NULL,

    amount_cents INTEGER NOT NULL
        CHECK (
            typeof(amount_cents) = 'integer'
            AND amount_cents BETWEEN 1 AND 999999999
        ),

    contribution_date TEXT NOT NULL,

    FOREIGN KEY (goal_id)
        REFERENCES savings_goals(goal_id)
        ON DELETE CASCADE

);


CREATE INDEX IF NOT EXISTS idx_contributions_goal
ON savings_contributions(goal_id);
