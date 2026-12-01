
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
    create_user,
    database_connection,
    get_connection,
    get_categories,
    get_accounts,
)


# ==================================================
# 1. TEST FIXTURES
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


@pytest.fixture
def user_id(database_path):
    """
    Create a test user and return the generated user ID.

    Default categories are created automatically when
    create_user() is executed.
    """

    return create_user(
        "database-test@example.com",
        "test-password-hash",
        database_path,
    )


# ==================================================
# 2. HELPER FUNCTIONS
# ==================================================

def create_account(db_path, user_id, currency="USD"):
    """Create a test financial account belonging to a user."""

    with database_connection(db_path) as connection:

        cursor = connection.execute(
            """
            INSERT INTO accounts (
                user_id,
                name,
                account_type,
                currency,
                opening_balance
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                "Test Account",
                "bank",
                currency,
                "1000.00",
            ),
        )

        return cursor.lastrowid


def get_category_id(db_path, user_id, name, category_type):
    """Retrieve a category ID belonging to a specific user."""

    with database_connection(db_path) as connection:

        result = connection.execute(
            """
            SELECT category_id
            FROM categories
            WHERE user_id = ?
              AND name = ?
              AND type = ?
            """,
            (user_id, name, category_type),
        ).fetchone()

        assert result is not None, (
            f"Category '{name}' ({category_type}) was not found."
        )

        return result["category_id"]


def create_transaction(
    db_path,
    user_id,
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
                user_id,
                account_id,
                category_id,
                description,
                amount,
                currency,
                type,
                transaction_date
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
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
    """All application tables should exist."""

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
            "users",
            "accounts",
            "categories",
            "transactions",
            "budgets",
        }

        assert expected_tables.issubset(table_names)

    finally:
        connection.close()


def test_default_categories(database_path, user_id):
    """The database should contain ten default categories."""

    categories = get_categories(user_id, database_path)

    assert len(categories) == 10


def test_default_category_types(database_path, user_id):
    """Default categories should have the expected types."""

    categories = get_categories(user_id, database_path)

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


def test_database_initialisation_is_repeatable(
    database_path,
    user_id,
):
    """
    Initialising the database twice must not duplicate
    existing tables or the user's default categories.
    """

    init_db(database_path)

    categories = get_categories(user_id, database_path)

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


def test_transaction_requires_valid_account(
    database_path,
    user_id,
):
    """A transaction cannot reference a nonexistent account."""

    expense_id = get_category_id(
        database_path,
        user_id,
        "Food",
        "expense",
    )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO transactions (
                    user_id,
                    account_id,
                    category_id,
                    description,
                    amount,
                    currency,
                    type,
                    transaction_date
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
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

def test_valid_transaction_can_be_created(
    database_path,
    user_id,
):
    """A valid transaction should be inserted successfully."""

    account_id = create_account(database_path, user_id)

    expense_id = get_category_id(
        database_path,
        user_id,
        "Food",
        "expense",
    )

    create_transaction(
        database_path,
        user_id,
        account_id,
        expense_id,
    )

    with database_connection(database_path) as connection:

        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()[0]

    assert result == 1


def test_transaction_category_must_match_type(
    database_path,
    user_id,
):
    """An expense transaction cannot use an income category."""

    account_id = create_account(database_path, user_id)

    income_id = get_category_id(
        database_path,
        user_id,
        "Salary",
        "income",
    )

    with pytest.raises(sqlite3.IntegrityError):

        create_transaction(
            database_path,
            user_id,
            account_id,
            income_id,
            transaction_type="expense",
        )


def test_transaction_currency_must_match_account(
    database_path,
    user_id,
):
    """A transaction currency must match its account currency."""

    account_id = create_account(
        database_path,
        user_id,
        currency="USD",
    )

    expense_id = get_category_id(
        database_path,
        user_id,
        "Food",
        "expense",
    )

    with pytest.raises(sqlite3.IntegrityError):

        create_transaction(
            database_path,
            user_id,
            account_id,
            expense_id,
            transaction_type="expense",
            currency="EUR",
        )


# ==================================================
# 6. BUDGET VALIDATION TESTS
# ==================================================

def test_valid_budget_can_be_created(
    database_path,
    user_id,
):
    """A budget using an expense category should be accepted."""

    food_id = get_category_id(
        database_path,
        user_id,
        "Food",
        "expense",
    )

    with database_connection(database_path) as connection:

        connection.execute(
            """
            INSERT INTO budgets (
                user_id,
                category_id,
                amount_limit,
                currency,
                month
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                food_id,
                "300.00",
                "USD",
                "2026-12",
            ),
        )

        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM budgets
            WHERE user_id = ?
            """,
            (user_id,),
        ).fetchone()[0]

    assert result == 1


def test_budget_cannot_use_income_category(
    database_path,
    user_id,
):
    """An income category cannot be used for a budget."""

    salary_id = get_category_id(
        database_path,
        user_id,
        "Salary",
        "income",
    )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO budgets (
                    user_id,
                    category_id,
                    amount_limit,
                    currency,
                    month
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    salary_id,
                    "500.00",
                    "USD",
                    "2026-12",
                ),
            )


def test_duplicate_budget_is_rejected(
    database_path,
    user_id,
):
    """
    A category cannot have two budgets for the same
    month and currency.
    """

    food_id = get_category_id(
        database_path,
        user_id,
        "Food",
        "expense",
    )

    with database_connection(database_path) as connection:

        connection.execute(
            """
            INSERT INTO budgets (
                user_id,
                category_id,
                amount_limit,
                currency,
                month
            )
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                food_id,
                "300.00",
                "USD",
                "2026-12",
            ),
        )

    with pytest.raises(sqlite3.IntegrityError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO budgets (
                    user_id,
                    category_id,
                    amount_limit,
                    currency,
                    month
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    food_id,
                    "400.00",
                    "USD",
                    "2026-12",
                ),
            )


# ==================================================
# 7. ACCOUNT VALIDATION TESTS
# ==================================================

def test_account_currency_cannot_change_after_transactions(
    database_path,
    user_id,
):
    """An account currency cannot change after transactions exist."""

    account_id = create_account(database_path, user_id)

    expense_id = get_category_id(
        database_path,
        user_id,
        "Food",
        "expense",
    )

    create_transaction(
        database_path,
        user_id,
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
                  AND user_id = ?
                """,
                ("EUR", account_id, user_id),
            )


def test_get_accounts_returns_created_account(
    database_path,
    user_id,
):
    """The account retrieval function should return created accounts."""

    create_account(database_path, user_id)

    accounts = get_accounts(user_id, database_path)

    assert len(accounts) == 1
    assert accounts[0]["name"] == "Test Account"
    assert accounts[0]["currency"] == "USD"


# ==================================================
# 8. DATABASE TRANSACTION MANAGEMENT TESTS
# ==================================================

def test_database_transaction_rolls_back_on_error(
    database_path,
    user_id,
):
    """Changes should be rolled back when an exception occurs."""

    with pytest.raises(RuntimeError):

        with database_connection(database_path) as connection:

            connection.execute(
                """
                INSERT INTO accounts (
                    user_id,
                    name,
                    account_type,
                    currency,
                    opening_balance
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    "Rollback Account",
                    "bank",
                    "USD",
                    "0",
                ),
            )

            raise RuntimeError("Simulated database failure")

    with database_connection(database_path) as connection:

        result = connection.execute(
            """
            SELECT COUNT(*)
            FROM accounts
            WHERE user_id = ?
              AND name = ?
            """,
            (user_id, "Rollback Account"),
        ).fetchone()[0]

    assert result == 0
