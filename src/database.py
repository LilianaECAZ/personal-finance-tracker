
"""
Personal Finance Tracker
Database configuration, connection management,
schema creation and default data initialisation.
"""

import sqlite3
from pathlib import Path
from contextlib import contextmanager


# ==================================================
# 1. DATABASE CONFIGURATION
# ==================================================

BASE_DIR = Path(__file__).resolve().parent.parent

INSTANCE_DIR = BASE_DIR / "instance"

DEFAULT_DB = INSTANCE_DIR / "personal_finance.db"

# Compatibility aliases for application configuration
DATABASE = DEFAULT_DB
DATABASE_PATH = DEFAULT_DB


# ==================================================
# 2. DATABASE CONNECTION MANAGEMENT
# ==================================================

def get_connection(db_path=None):
    """
    Create a SQLite database connection.

    Args:
        db_path: Optional custom database path.
                 Mainly used for automated testing.

    Returns:
        sqlite3.Connection
    """

    path = Path(db_path) if db_path else DEFAULT_DB

    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(path))

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


@contextmanager
def database_connection(db_path=None):
    """
    Manage database transactions.

    Commits when successful.
    Rolls back when an exception occurs.
    Always closes the connection.
    """

    connection = get_connection(db_path)

    try:
        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()


# ==================================================
# 3. DATABASE INITIALISATION
# ==================================================

def init_db(db_path=None):
    """
    Create the database tables, constraints,
    indexes and default categories.

    Safe to execute multiple times.
    """

    with database_connection(db_path) as connection:

        connection.executescript("""

        PRAGMA foreign_keys = ON;


        -- ==========================================
        -- TABLE 1: ACCOUNTS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS accounts (

            account_id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            account_type TEXT NOT NULL
                CHECK (
                    account_type IN (
                        'cash',
                        'bank',
                        'savings',
                        'credit_card',
                        'other'
                    )
                ),

            currency TEXT NOT NULL
                CHECK (
                    length(currency) = 3
                    AND currency = upper(currency)
                ),

            opening_balance TEXT NOT NULL DEFAULT '0'
                CHECK (length(trim(opening_balance)) > 0),

            is_active INTEGER NOT NULL DEFAULT 1
                CHECK (is_active IN (0, 1)),

            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            updated_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            UNIQUE(name, currency)

        );


        -- ==========================================
        -- TABLE 2: CATEGORIES
        -- ==========================================

        CREATE TABLE IF NOT EXISTS categories (

            category_id INTEGER PRIMARY KEY AUTOINCREMENT,

            name TEXT NOT NULL,

            type TEXT NOT NULL
                CHECK (type IN ('income', 'expense')),

            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            UNIQUE(name, type)

        );


        -- ==========================================
        -- TABLE 3: TRANSACTIONS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS transactions (

            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,

            account_id INTEGER NOT NULL,

            category_id INTEGER NOT NULL,

            description TEXT NOT NULL,

            amount TEXT NOT NULL
                CHECK (
                    length(trim(amount)) > 0
                    AND CAST(amount AS REAL) > 0
                ),

            currency TEXT NOT NULL
                CHECK (
                    length(currency) = 3
                    AND currency = upper(currency)
                ),

            type TEXT NOT NULL
                CHECK (type IN ('income', 'expense')),

            transaction_date TEXT NOT NULL
                CHECK (
                    length(transaction_date) = 10
                    AND transaction_date GLOB
                    '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
                ),

            notes TEXT,

            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            updated_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (account_id)
                REFERENCES accounts(account_id)
                ON DELETE RESTRICT,

            FOREIGN KEY (category_id)
                REFERENCES categories(category_id)
                ON DELETE RESTRICT

        );


        -- ==========================================
        -- TABLE 4: BUDGETS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS budgets (

            budget_id INTEGER PRIMARY KEY AUTOINCREMENT,

            category_id INTEGER NOT NULL,

            amount_limit TEXT NOT NULL
                CHECK (
                    length(trim(amount_limit)) > 0
                    AND CAST(amount_limit AS REAL) > 0
                ),

            currency TEXT NOT NULL
                CHECK (
                    length(currency) = 3
                    AND currency = upper(currency)
                ),

            month TEXT NOT NULL
                CHECK (
                    length(month) = 7
                    AND month GLOB
                    '[0-9][0-9][0-9][0-9]-[0-9][0-9]'
                    AND substr(month, 6, 2)
                        BETWEEN '01' AND '12'
                ),

            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            updated_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (category_id)
                REFERENCES categories(category_id)
                ON DELETE RESTRICT,

            UNIQUE(category_id, month, currency)

        );


        -- ==========================================
        -- 4. DATA INTEGRITY TRIGGERS
        -- ==========================================

        -- Transaction category must match transaction type.

        CREATE TRIGGER IF NOT EXISTS
        validate_transaction_category_insert

        BEFORE INSERT ON transactions

        FOR EACH ROW

        WHEN NOT EXISTS (

            SELECT 1
            FROM categories

            WHERE category_id = NEW.category_id
            AND type = NEW.type

        )

        BEGIN

            SELECT RAISE(
                ABORT,
                'Transaction type must match category type'
            );

        END;


        CREATE TRIGGER IF NOT EXISTS
        validate_transaction_category_update

        BEFORE UPDATE OF category_id, type
        ON transactions

        FOR EACH ROW

        WHEN NOT EXISTS (

            SELECT 1
            FROM categories

            WHERE category_id = NEW.category_id
            AND type = NEW.type

        )

        BEGIN

            SELECT RAISE(
                ABORT,
                'Transaction type must match category type'
            );

        END;


        -- Transaction currency must match account currency.

        CREATE TRIGGER IF NOT EXISTS
        validate_transaction_account_currency

        BEFORE INSERT ON transactions

        FOR EACH ROW

        WHEN NOT EXISTS (

            SELECT 1
            FROM accounts

            WHERE account_id = NEW.account_id
            AND currency = NEW.currency

        )

        BEGIN

            SELECT RAISE(
                ABORT,
                'Transaction currency must match account currency'
            );

        END;


        CREATE TRIGGER IF NOT EXISTS
        validate_transaction_currency_update

        BEFORE UPDATE OF account_id, currency
        ON transactions

        FOR EACH ROW

        WHEN NOT EXISTS (

            SELECT 1
            FROM accounts

            WHERE account_id = NEW.account_id
            AND currency = NEW.currency

        )

        BEGIN

            SELECT RAISE(
                ABORT,
                'Transaction currency must match account currency'
            );

        END;


        -- Budgets must belong to expense categories.

        CREATE TRIGGER IF NOT EXISTS
        validate_budget_category_insert

        BEFORE INSERT ON budgets

        FOR EACH ROW

        WHEN NOT EXISTS (

            SELECT 1
            FROM categories

            WHERE category_id = NEW.category_id
            AND type = 'expense'

        )

        BEGIN

            SELECT RAISE(
                ABORT,
                'Budgets must use expense categories'
            );

        END;


        CREATE TRIGGER IF NOT EXISTS
        validate_budget_category_update

        BEFORE UPDATE OF category_id
        ON budgets

        FOR EACH ROW

        WHEN NOT EXISTS (

            SELECT 1
            FROM categories

            WHERE category_id = NEW.category_id
            AND type = 'expense'

        )

        BEGIN

            SELECT RAISE(
                ABORT,
                'Budgets must use expense categories'
            );

        END;


        -- Prevent account currency changes when transactions exist.

        CREATE TRIGGER IF NOT EXISTS
        prevent_account_currency_change

        BEFORE UPDATE OF currency ON accounts

        FOR EACH ROW

        WHEN EXISTS (

            SELECT 1
            FROM transactions

            WHERE account_id = OLD.account_id

        )

        AND NEW.currency != OLD.currency

        BEGIN

            SELECT RAISE(
                ABORT,
                'Cannot change currency of an account with transactions'
            );

        END;


        -- ==========================================
        -- 5. AUTOMATIC UPDATED_AT MANAGEMENT
        -- ==========================================

        CREATE TRIGGER IF NOT EXISTS
        update_transaction_timestamp

        AFTER UPDATE ON transactions

        FOR EACH ROW

        BEGIN

            UPDATE transactions

            SET updated_at = CURRENT_TIMESTAMP

            WHERE transaction_id = NEW.transaction_id;

        END;


        CREATE TRIGGER IF NOT EXISTS
        update_budget_timestamp

        AFTER UPDATE ON budgets

        FOR EACH ROW

        BEGIN

            UPDATE budgets

            SET updated_at = CURRENT_TIMESTAMP

            WHERE budget_id = NEW.budget_id;

        END;


        CREATE TRIGGER IF NOT EXISTS
        update_account_timestamp

        AFTER UPDATE ON accounts

        FOR EACH ROW

        BEGIN

            UPDATE accounts

            SET updated_at = CURRENT_TIMESTAMP

            WHERE account_id = NEW.account_id;

        END;


        -- ==========================================
        -- 6. DATABASE INDEXES
        -- ==========================================

        CREATE INDEX IF NOT EXISTS
        idx_transactions_date

        ON transactions(transaction_date);


        CREATE INDEX IF NOT EXISTS
        idx_transactions_account

        ON transactions(account_id);


        CREATE INDEX IF NOT EXISTS
        idx_transactions_category

        ON transactions(category_id);


        CREATE INDEX IF NOT EXISTS
        idx_transactions_type

        ON transactions(type);


        CREATE INDEX IF NOT EXISTS
        idx_budgets_month

        ON budgets(month);


        """)


        # ==========================================
        # 7. DEFAULT CATEGORIES
        # ==========================================

        default_categories = [

            # Income
            ("Salary", "income"),
            ("Freelance", "income"),
            ("Other Income", "income"),

            # Expenses
            ("Food", "expense"),
            ("Housing", "expense"),
            ("Transportation", "expense"),
            ("Healthcare", "expense"),
            ("Utilities", "expense"),
            ("Entertainment", "expense"),
            ("Other Expenses", "expense")

        ]

        connection.executemany("""

            INSERT OR IGNORE INTO categories
                (name, type)

            VALUES (?, ?)

        """, default_categories)


# ==================================================
# 8. DATABASE QUERY FUNCTIONS
# ==================================================

def get_categories(db_path=None):
    """
    Retrieve all available categories.
    """

    with database_connection(db_path) as connection:

        rows = connection.execute("""

            SELECT
                category_id,
                name,
                type

            FROM categories

            ORDER BY type, name

        """).fetchall()

        return [dict(row) for row in rows]


def get_accounts(db_path=None):
    """
    Retrieve all financial accounts.
    """

    with database_connection(db_path) as connection:

        rows = connection.execute("""

            SELECT
                account_id,
                name,
                account_type,
                currency,
                opening_balance,
                is_active

            FROM accounts

            ORDER BY name

        """).fetchall()

        return [dict(row) for row in rows]


def get_database_path():
    """
    Return the default database location.
    """

    return DEFAULT_DB


# ==================================================
# 9. DIRECT EXECUTION
# ==================================================

if __name__ == "__main__":

    init_db()

    print("Database initialised successfully!")

    print(f"Database location: {DEFAULT_DB}")

    print("\\nAvailable categories:")

    for category in get_categories():

        print(
            f"{category['category_id']}: "
            f"{category['name']} "
            f"({category['type']})"
        )
