
"""
Automated tests for the Personal Finance Tracker database.

Tests cover:
- Database initialisation
- Database tables and default categories
- Foreign key enforcement
- Account and transaction relationships
- Transaction category validation
- Currency consistency
- Budget validation
- Unique budget constraints
- Account currency protection
- Database transaction rollback
"""

import sqlite3
import pytest

from src.database import (
    init_db,
    database_connection,
    get_connection,
    get_categories,
    get_accounts,
)


# ==================================================
# 1. TEST FIXTURE
# ==================================================

@pytest.fixture
def database_path(tmp_path):
    """
    Create a separate temporary database for each test.
    This prevents tests from modifying the real database.
    """

    db_path = tmp_path / "test_finance.db"

    init_db(db_path)

    return db_path


# ==================================================
# 2. HELPER FUNCTIONS
# ==================================================

def create_account(db_path, currency="USD"):
    """Create a test financial account."""

    with database_connection(db_path) as connection:

        cursor = connection.execute(
            """
            INSERT INTO accounts
                (name, account_type, currency, opening_balance)
            VALUES (?, ?, ?, ?)
            """,
            ("Test Account", "bank", currency, "1000.00"),
        )

        return cursor.lastrowid


def get_category_id(db_path, name, category_type):
    """Retrieve a category ID."""

    with database_connection(db_path) as connection:

        result = connection.execute(
            """
            SELECT category_id
            FROM categories
            WHERE name = ? AND type = ?
            """,
            (name, category_type),
        ).fetchone()

        return result["category_id"]


def create_transaction(
    db_path,
    account_id,
    category_id,
    transaction_type="expense",
    currency="USD",
):
    """Create a valid test transaction."""

    with database_connection(db_path) as connection:

        connection.execute(
            """
            INSERT INTO transactions (
                account_id,
                category_id,
                description,
                amount,
                currency,
                type,
                transaction_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                account_id,
                category_id,
                "Test transaction",
                "25.50",
                currency,
                transaction_type,
                "2026-12-01",
            ),
        )


# ==================================================
# 3. DATABASE INITIALISATION TESTS
# ==================================================

def test_database_initialisation(database_path):
    """Database file should be created."""

    assert database_path.exists()


def test_required_tables_exist(database_path):
    """All four application tables should exist."""

    connection = get_connection(database_path)

    try:
        tables = connection.execute(
            """
            SELECT name
            FROM sqlite_master
            WHERE type = 'table'
            """
        ).fetchall()

        table_names = {row["name"] for row in tables}

        expected_tables = {
            "accounts",
            "categories",
            "transactions",
            "budgets",
        }

        assert expected_tables.issubset(table_names)

    finally:
        connection.close()


def test_default_categories(database_path):
    """The database should contain ten default categories."""

    categories = get_categories(database_path)

    assert len(categories) == 10


def test_default_category_types(database_path):
    """Default categories should have the expected types."""

    categories = get_categories(database_path)

    income_categories = [
        category for category in categories
        if category["type"] == "income"
    ]

    expense_categories = [
        category for category in categories
        if category["type"] == "expense"
    ]

    assert len(income_categories) == 3
    assert len(expense_categories) == 7


def test_database_initialisation_is_repeatable(database_path):
    """Initialising the database twice must not duplicate categories."""

    init_db(database_path)

    categories = get_categories(database_path)

    assert len(categories) == 10


# ==================================================
# 4. FOREIGN KEY TESTS
# ==================================================

def test_foreign_keys_are_enabled(database_path):
    """SQLite foreign key enforcement should be enabled."""

    connection = get_connection(database_path)

    try:
        result = connection.execute(
            "PRAGMA foreign_keys"
        ).fetchone()

        assert result[0] == 1

    finally:
        connection.close()


def test_transaction_requires_valid_account(database_path):
    """A transaction cannot reference a nonexistent account."""

    expense_id = get_category_id(
        database_path, "Food", "expense"
    )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO transactions (
                    account_id,
                    category_id,
                    description,
                    amount,
                    currency,
                    type,
                    transaction_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    9999,
                    expense_id,
                    "Invalid account transaction",
                    "20.00",
                    "USD",
                    "expense",
                    "2026-12-01",
                ),
            )


# ==================================================
# 5. TRANSACTION VALIDATION TESTS
# ==================================================

def test_valid_transaction_can_be_created(database_path):
    """A valid transaction should be inserted successfully."""

    account_id = create_account(database_path)

    expense_id = get_category_id(
        database_path, "Food", "expense"
    )

    create_transaction(
        database_path,
        account_id,
        expense_id,
    )

    with database_connection(database_path) as connection:

        result = connection.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]

    assert result == 1


def test_transaction_category_must_match_type(database_path):
    """An expense transaction cannot use an income category."""

    account_id = create_account(database_path)

    income_id = get_category_id(
        database_path, "Salary", "income"
    )

    with pytest.raises(sqlite3.IntegrityError):

        create_transaction(
            database_path,
            account_id,
            income_id,
            transaction_type="expense",
        )


def test_transaction_currency_must_match_account(database_path):
    """A transaction currency must match its account currency."""

    account_id = create_account(database_path, currency="USD")

    expense_id = get_category_id(
        database_path, "Food", "expense"
    )

    with pytest.raises(sqlite3.IntegrityError):

        create_transaction(
            database_path,
            account_id,
            expense_id,
            transaction_type="expense",
            currency="EUR",
        )


# ==================================================
# 6. BUDGET VALIDATION TESTS
# ==================================================

def test_valid_budget_can_be_created(database_path):
    """A budget using an expense category should be accepted."""

    food_id = get_category_id(
        database_path, "Food", "expense"
    )

    with database_connection(database_path) as connection:

        connection.execute(
            """
            INSERT INTO budgets (
                category_id,
                amount_limit,
                currency,
                month
            )
            VALUES (?, ?, ?, ?)
            """,
            (food_id, "300.00", "USD", "2026-12"),
        )

        result = connection.execute(
            "SELECT COUNT(*) FROM budgets"
        ).fetchone()[0]

    assert result == 1


def test_budget_cannot_use_income_category(database_path):
    """An income category cannot be used for a budget."""

    salary_id = get_category_id(
        database_path, "Salary", "income"
    )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO budgets (
                    category_id,
                    amount_limit,
                    currency,
                    month
                )
                VALUES (?, ?, ?, ?)
                """,
                (salary_id, "500.00", "USD", "2026-12"),
            )


def test_duplicate_budget_is_rejected(database_path):
    """
    A category cannot have two budgets for the same
    month and currency.
    """

    food_id = get_category_id(
        database_path, "Food", "expense"
    )

    with database_connection(database_path) as connection:

        connection.execute(
            """
            INSERT INTO budgets (
                category_id,
                amount_limit,
                currency,
                month
            )
            VALUES (?, ?, ?, ?)
            """,
            (food_id, "300.00", "USD", "2026-12"),
        )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO budgets (
                    category_id,
                    amount_limit,
                    currency,
                    month
                )
                VALUES (?, ?, ?, ?)
                """,
                (food_id, "400.00", "USD", "2026-12"),
            )


# ==================================================
# 7. ACCOUNT VALIDATION TESTS
# ==================================================

def test_account_currency_cannot_change_after_transactions(database_path):
    """An account currency cannot change after transactions exist."""

    account_id = create_account(database_path)

    expense_id = get_category_id(
        database_path, "Food", "expense"
    )

    create_transaction(
        database_path,
        account_id,
        expense_id,
    )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                UPDATE accounts
                SET currency = ?
                WHERE account_id = ?
                """,
                ("EUR", account_id),
            )


def test_get_accounts_returns_created_account(database_path):
    """The account retrieval function should return created accounts."""

    create_account(database_path)

    accounts = get_accounts(database_path)

    assert len(accounts) == 1
    assert accounts[0]["name"] == "Test Account"
    assert accounts[0]["currency"] == "USD"


# ==================================================
# 8. DATABASE TRANSACTION MANAGEMENT TESTS
# ==================================================

def test_database_transaction_rolls_back_on_error(database_path):
    """Changes should be rolled back when an exception occurs."""

    with pytest.raises(RuntimeError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO accounts (
                    name,
                    account_type,
                    currency,
                    opening_balance
                )
                VALUES (?, ?, ?, ?)
                """,
                ("Rollback Account", "bank", "USD", "0"),
            )

            raise RuntimeError("Simulated database failure")

    with database_connection(database_path) as connection:

        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM accounts
            WHERE name = ?
            """,
            ("Rollback Account",),
        ).fetchone()[0]

    assert result == 0
