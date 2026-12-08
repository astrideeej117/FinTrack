# FinTrack Database Documentation

## Overview

FinTrack uses SQLite as its initial relational database management system. The database stores financial transactions and their associated categories.

## Database Tables

### Categories

Stores the available income and expense categories.

| Attribute | Data Type | Constraint |
|---|---|---|
| category_id | INTEGER | Primary key |
| name | TEXT | Not null |
| type | TEXT | Income or expense |

The combination of category name and type must be unique.

### Transactions

Stores individual financial transactions.

| Attribute | Data Type | Constraint |
|---|---|---|
| transaction_id | INTEGER | Primary key |
| category_id | INTEGER | Foreign key, not null |
| amount_cents | INTEGER | Positive integer, not null |
| description | TEXT | Optional |
| transaction_date | TEXT | Not null |

## Relationships

The relationship between categories and transactions is one-to-many.

A category can contain multiple transactions, but each transaction belongs to exactly one category.

## Design Decisions

### Monetary Precision

Financial amounts are stored as integer cents instead of floating-point numbers to prevent rounding errors during monetary calculations.

### Data Normalization

Transaction categories are stored separately to reduce redundancy and improve data consistency.

### Referential Integrity

Foreign keys associate transactions with valid categories. SQLite foreign key enforcement must be enabled for every database connection.

### Seed Data

Default transaction categories are initialized through seed.sql. The script is designed to be idempotent.

### Privacy and Security

Local database files are excluded from version control. Development and testing use fictional financial information.

## Future Improvements

- User accounts and authentication
- Monthly budgets
- Savings goals
- Database indexes
- Database migrations
- PostgreSQL integration
- User-specific access controls