
"""
Personal Finance Tracker
Database configuration, connection management,
schema creation, user ownership and default categories.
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

DATABASE = DEFAULT_DB
DATABASE_PATH = DEFAULT_DB


# ==================================================
# 2. DATABASE CONNECTION MANAGEMENT
# ==================================================

def get_connection(db_path=None):
    """Create a SQLite database connection."""

    path = Path(db_path) if db_path else DEFAULT_DB
    path.parent.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(str(path))
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    return connection


@contextmanager
def database_connection(db_path=None):
    """Manage database transactions and connections."""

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
# 3. DEFAULT CATEGORIES
# ==================================================

DEFAULT_CATEGORIES = [
    ("Salary", "income"),
    ("Freelance", "income"),
    ("Other Income", "income"),
    ("Food", "expense"),
    ("Housing", "expense"),
    ("Transportation", "expense"),
    ("Healthcare", "expense"),
    ("Utilities", "expense"),
    ("Entertainment", "expense"),
    ("Other Expenses", "expense"),
]


def create_default_categories(user_id, db_path=None):
    """Create the default categories for a specific user."""

    with database_connection(db_path) as connection:
        connection.executemany(
            """
            INSERT OR IGNORE INTO categories
                (user_id, name, type)
            VALUES (?, ?, ?)
            """,
            [
                (user_id, name, category_type)
                for name, category_type in DEFAULT_CATEGORIES
            ],
        )


# ==================================================
# 4. DATABASE INITIALISATION
# ==================================================

def init_db(db_path=None):
    """
    Create all tables, constraints, triggers and indexes.

    This creates a fresh schema. It does not migrate
    an existing database with the previous schema.
    """

    with database_connection(db_path) as connection:

        connection.executescript("""

        PRAGMA foreign_keys = ON;

        -- ==========================================
        -- TABLE 1: USERS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS users (

            user_id INTEGER PRIMARY KEY AUTOINCREMENT,

            email TEXT NOT NULL COLLATE NOCASE UNIQUE,

            password_hash TEXT NOT NULL,

            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP

        );


        -- ==========================================
        -- TABLE 2: ACCOUNTS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS accounts (

            account_id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id INTEGER NOT NULL,

            name TEXT NOT NULL
                CHECK (length(trim(name)) BETWEEN 2 AND 80),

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

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE,

            UNIQUE(account_id, user_id),

            UNIQUE(user_id, name, currency)

        );


        -- ==========================================
        -- TABLE 3: CATEGORIES
        -- ==========================================

        CREATE TABLE IF NOT EXISTS categories (

            category_id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id INTEGER NOT NULL,

            name TEXT NOT NULL
                CHECK (length(trim(name)) BETWEEN 2 AND 50),

            type TEXT NOT NULL
                CHECK (type IN ('income', 'expense')),

            created_at TEXT NOT NULL
                DEFAULT CURRENT_TIMESTAMP,

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE,

            UNIQUE(category_id, user_id),

            UNIQUE(user_id, name, type)

        );


        -- ==========================================
        -- TABLE 4: TRANSACTIONS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS transactions (

            transaction_id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id INTEGER NOT NULL,

            account_id INTEGER NOT NULL,

            category_id INTEGER NOT NULL,

            description TEXT NOT NULL
                CHECK (length(trim(description)) > 0),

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

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE,

            FOREIGN KEY (account_id, user_id)
                REFERENCES accounts(account_id, user_id)
                ON DELETE CASCADE,

            FOREIGN KEY (category_id, user_id)
                REFERENCES categories(category_id, user_id)
                ON DELETE CASCADE

        );


        -- ==========================================
        -- TABLE 5: BUDGETS
        -- ==========================================

        CREATE TABLE IF NOT EXISTS budgets (

            budget_id INTEGER PRIMARY KEY AUTOINCREMENT,

            user_id INTEGER NOT NULL,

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

            FOREIGN KEY (user_id)
                REFERENCES users(user_id)
                ON DELETE CASCADE,

            FOREIGN KEY (category_id, user_id)
                REFERENCES categories(category_id, user_id)
                ON DELETE CASCADE,

            UNIQUE(category_id, month, currency)

        );


        -- ==========================================
        -- 5. DATA INTEGRITY TRIGGERS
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
              AND user_id = NEW.user_id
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

        BEFORE UPDATE OF category_id, type, user_id
        ON transactions

        FOR EACH ROW

        WHEN NOT EXISTS (
            SELECT 1
            FROM categories
            WHERE category_id = NEW.category_id
              AND user_id = NEW.user_id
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
              AND user_id = NEW.user_id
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

        BEFORE UPDATE OF account_id, currency, user_id
        ON transactions

        FOR EACH ROW

        WHEN NOT EXISTS (
            SELECT 1
            FROM accounts
            WHERE account_id = NEW.account_id
              AND user_id = NEW.user_id
              AND currency = NEW.currency
        )

        BEGIN
            SELECT RAISE(
                ABORT,
                'Transaction currency must match account currency'
            );
        END;


        -- Budgets must use expense categories.

        CREATE TRIGGER IF NOT EXISTS
        validate_budget_category_insert

        BEFORE INSERT ON budgets

        FOR EACH ROW

        WHEN NOT EXISTS (
            SELECT 1
            FROM categories
            WHERE category_id = NEW.category_id
              AND user_id = NEW.user_id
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

        BEFORE UPDATE OF category_id, user_id
        ON budgets

        FOR EACH ROW

        WHEN NOT EXISTS (
            SELECT 1
            FROM categories
            WHERE category_id = NEW.category_id
              AND user_id = NEW.user_id
              AND type = 'expense'
        )

        BEGIN
            SELECT RAISE(
                ABORT,
                'Budgets must use expense categories'
            );
        END;


        -- Prevent changing account currency after transactions exist.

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
        -- 6. AUTOMATIC UPDATED_AT MANAGEMENT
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
        -- 7. DATABASE INDEXES
        -- ==========================================

        CREATE INDEX IF NOT EXISTS
        idx_accounts_user
        ON accounts(user_id);

        CREATE INDEX IF NOT EXISTS
        idx_categories_user
        ON categories(user_id);

        CREATE INDEX IF NOT EXISTS
        idx_transactions_user_date
        ON transactions(user_id, transaction_date);

        CREATE INDEX IF NOT EXISTS
        idx_transactions_account
        ON transactions(account_id, user_id);

        CREATE INDEX IF NOT EXISTS
        idx_transactions_category
        ON transactions(category_id, user_id);

        CREATE INDEX IF NOT EXISTS
        idx_transactions_type
        ON transactions(user_id, type);

        CREATE INDEX IF NOT EXISTS
        idx_budgets_user_month
        ON budgets(user_id, month);

        """)


# ==================================================
# 5. USER DATABASE FUNCTIONS
# ==================================================

def create_user(email, password_hash, db_path=None):
    """
    Create a user and their default categories.

    Returns the new user ID.
    """

    email = email.strip().lower()

    with database_connection(db_path) as connection:

        cursor = connection.execute(
            """
            INSERT INTO users (email, password_hash)
            VALUES (?, ?)
            """,
            (email, password_hash),
        )

        user_id = cursor.lastrowid

        connection.executemany(
            """
            INSERT INTO categories (user_id, name, type)
            VALUES (?, ?, ?)
            """,
            [
                (user_id, name, category_type)
                for name, category_type in DEFAULT_CATEGORIES
            ],
        )

        return user_id


def get_user_by_email(email, db_path=None):
    """Retrieve a user by email address."""

    with database_connection(db_path) as connection:

        row = connection.execute(
            """
            SELECT user_id, email, password_hash, created_at
            FROM users
            WHERE email = ?
            """,
            (email.strip().lower(),),
        ).fetchone()

        return dict(row) if row else None


def get_user_by_id(user_id, db_path=None):
    """Retrieve a user by ID."""

    with database_connection(db_path) as connection:

        row = connection.execute(
            """
            SELECT user_id, email, created_at
            FROM users
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()

        return dict(row) if row else None


# ==================================================
# 6. USER-SPECIFIC QUERY FUNCTIONS
# ==================================================

def get_categories(user_id, db_path=None):
    """Retrieve categories belonging to a specific user."""

    with database_connection(db_path) as connection:

        rows = connection.execute(
            """
            SELECT category_id, name, type
            FROM categories
            WHERE user_id = ?
            ORDER BY type, name
            """,
            (user_id,),
        ).fetchall()

        return [dict(row) for row in rows]


def get_accounts(user_id, db_path=None):
    """Retrieve accounts belonging to a specific user."""

    with database_connection(db_path) as connection:

        rows = connection.execute(
            """
            SELECT
                account_id,
                name,
                account_type,
                currency,
                opening_balance,
                is_active
            FROM accounts
            WHERE user_id = ?
            ORDER BY name
            """,
            (user_id,),
        ).fetchall()

        return [dict(row) for row in rows]


def get_database_path():
    """Return the default database location."""

    return DEFAULT_DB


# ==================================================
# 7. DIRECT EXECUTION
# ==================================================

if __name__ == "__main__":

    init_db()

    print("Database initialised successfully!")
    print(f"Database location: {DEFAULT_DB}")
    print("Default categories will be created for each new user.")
    