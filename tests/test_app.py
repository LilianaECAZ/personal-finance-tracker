
import sqlite3
from contextlib import contextmanager

import pytest

from src.app import create_app
from src.database import create_user


# ==================================================
# 1. APPLICATION FIXTURES
# ==================================================

@pytest.fixture
def app(tmp_path):
    """Create an isolated Flask application and test user."""

    database_path = tmp_path / "test_finance.db"

    application = create_app({
        "TESTING": True,
        "DATABASE": str(database_path),
        "SECRET_KEY": "test-secret-key",
        "WTF_CSRF_ENABLED": False,
    })

    # Create a test user and their default categories.
    user_id = create_user(
        "test@example.com",
        "test-password-hash",
        str(database_path),
    )

    application.config["TEST_USER_ID"] = user_id

    yield application


@pytest.fixture
def client(app):
    """Create an authenticated Flask test client."""

    test_client = app.test_client()

    # Authenticate using the session structure used by src.app.
    with test_client.session_transaction() as session:
        session["user_id"] = app.config["TEST_USER_ID"]
        session.permanent = True

    return test_client


# ==================================================
# 2. DATABASE HELPERS
# ==================================================

@contextmanager
def get_db_connection(app):
    """Open a connection to the application's test database."""

    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
    finally:
        connection.close()


def get_category_id(app, category_name):
    """Retrieve a category belonging to the test user."""

    user_id = app.config["TEST_USER_ID"]

    with get_db_connection(app) as connection:
        category = connection.execute(
            """
            SELECT category_id
            FROM categories
            WHERE name = ?
              AND user_id = ?
            """,
            (category_name, user_id),
        ).fetchone()

    assert category is not None, (
        f"Category not found: {category_name}"
    )

    return category["category_id"]


def get_account_id(app, account_name="Main USD Account"):
    """Retrieve an account belonging to the test user."""

    user_id = app.config["TEST_USER_ID"]

    with get_db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT account_id
            FROM accounts
            WHERE name = ?
              AND user_id = ?
            """,
            (account_name, user_id),
        ).fetchone()

    assert account is not None, (
        f"Account not found: {account_name}"
    )

    return account["account_id"]


def create_test_account(
    client,
    name="Main USD Account",
    currency="USD",
):
    """Create an account through the application route."""

    return client.post(
        "/accounts",
        data={
            "name": name,
            "account_type": "bank",
            "currency": currency,
            "opening_balance": "1000.00",
        },
        follow_redirects=True,
    )


# ==================================================
# 3. HOME AND DASHBOARD TESTS
# ==================================================

def test_home_redirects_authenticated_user(client):
    response = client.get("/")

    assert response.status_code == 302
    assert "/dashboard" in response.location


def test_dashboard_loads_successfully(client):
    response = client.get("/dashboard")

    assert response.status_code == 200
    assert b"Personal Finance Tracker" in response.data


def test_dashboard_requires_authentication(app):
    unauthenticated_client = app.test_client()

    response = unauthenticated_client.get("/dashboard")

    assert response.status_code == 302
    assert "/login" in response.location


# ==================================================
# 4. HEALTH CHECK TESTS
# ==================================================

def test_health_endpoint_returns_success(client):
    response = client.get("/health")

    assert response.status_code == 200

    data = response.get_json()

    assert data["status"] == "healthy"
    assert data["database"] == "connected"


# ==================================================
# 5. ACCOUNT TESTS
# ==================================================

def test_create_account_successfully(client, app):
    response = create_test_account(client)

    assert response.status_code == 200

    account_id = get_account_id(app)

    assert account_id is not None


def test_create_account_with_invalid_name(client, app):
    response = client.post(
        "/accounts",
        data={
            "name": "A",
            "account_type": "bank",
            "currency": "USD",
            "opening_balance": "1000.00",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT *
            FROM accounts
            WHERE name = ?
              AND user_id = ?
            """,
            ("A", app.config["TEST_USER_ID"]),
        ).fetchone()

    assert account is None


def test_create_account_with_invalid_currency(client, app):
    response = client.post(
        "/accounts",
        data={
            "name": "Invalid Currency Account",
            "account_type": "bank",
            "currency": "US",
            "opening_balance": "1000.00",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT *
            FROM accounts
            WHERE name = ?
              AND user_id = ?
            """,
            (
                "Invalid Currency Account",
                app.config["TEST_USER_ID"],
            ),
        ).fetchone()

    assert account is None


def test_create_account_with_negative_balance(client, app):
    response = client.post(
        "/accounts",
        data={
            "name": "Negative Balance Account",
            "account_type": "bank",
            "currency": "USD",
            "opening_balance": "-100.00",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT *
            FROM accounts
            WHERE name = ?
              AND user_id = ?
            """,
            (
                "Negative Balance Account",
                app.config["TEST_USER_ID"],
            ),
        ).fetchone()

    assert account is None


def test_accounts_page_requires_authentication(app):
    unauthenticated_client = app.test_client()

    response = unauthenticated_client.get("/accounts")

    assert response.status_code == 302
    assert "/login" in response.location


# ==================================================
# 6. TRANSACTION TESTS
# ==================================================

def test_create_income_transaction(client, app):
    create_test_account(client)

    account_id = get_account_id(app)
    category_id = get_category_id(app, "Salary")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": "Monthly salary",
            "amount": "2500.00",
            "type": "income",
            "transaction_date": "2026-01-15",
            "notes": "Monthly salary payment",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT *
            FROM transactions
            WHERE description = ?
              AND user_id = ?
            """,
            ("Monthly salary", app.config["TEST_USER_ID"]),
        ).fetchone()

    assert transaction is not None
    assert transaction["type"] == "income"
    assert transaction["amount"] == "2500.00"


def test_create_expense_transaction(client, app):
    create_test_account(client)

    account_id = get_account_id(app)
    category_id = get_category_id(app, "Food")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": "Groceries",
            "amount": "75.50",
            "type": "expense",
            "transaction_date": "2026-01-16",
            "notes": "Weekly groceries",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT *
            FROM transactions
            WHERE description = ?
              AND user_id = ?
            """,
            ("Groceries", app.config["TEST_USER_ID"]),
        ).fetchone()

    assert transaction is not None
    assert transaction["type"] == "expense"
    assert transaction["amount"] == "75.50"


def test_transaction_rejects_invalid_amount(client, app):
    create_test_account(client)

    account_id = get_account_id(app)
    category_id = get_category_id(app, "Food")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": "Invalid expense",
            "amount": "-50.00",
            "type": "expense",
            "transaction_date": "2026-01-16",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT *
            FROM transactions
            WHERE description = ?
              AND user_id = ?
            """,
            ("Invalid expense", app.config["TEST_USER_ID"]),
        ).fetchone()

    assert transaction is None


def test_transaction_rejects_wrong_category_type(client, app):
    create_test_account(client)

    account_id = get_account_id(app)
    income_category_id = get_category_id(app, "Salary")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(income_category_id),
            "description": "Incorrect expense category",
            "amount": "100.00",
            "type": "expense",
            "transaction_date": "2026-01-16",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT *
            FROM transactions
            WHERE description = ?
              AND user_id = ?
            """,
            (
                "Incorrect expense category",
                app.config["TEST_USER_ID"],
            ),
        ).fetchone()

    assert transaction is None


# ==================================================
# 7. BUDGET TESTS
# ==================================================

def test_create_budget_successfully(client, app):
    create_test_account(client)

    category_id = get_category_id(app, "Food")

    response = client.post(
        "/budgets",
        data={
            "category_id": str(category_id),
            "amount_limit": "500.00",
            "currency": "USD",
            "month": "2026-01",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        budget = connection.execute(
            """
            SELECT *
            FROM budgets
            WHERE category_id = ?
              AND user_id = ?
            """,
            (category_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert budget is not None
    assert budget["amount_limit"] == "500.00"


def test_budget_rejects_income_category(client, app):
    category_id = get_category_id(app, "Salary")

    response = client.post(
        "/budgets",
        data={
            "category_id": str(category_id),
            "amount_limit": "500.00",
            "currency": "USD",
            "month": "2026-01",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        budget = connection.execute(
            """
            SELECT *
            FROM budgets
            WHERE category_id = ?
              AND user_id = ?
            """,
            (category_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert budget is None


# ==================================================
# 8. MULTI-CURRENCY TESTS
# ==================================================

def test_multiple_currency_accounts(client, app):
    create_test_account(
        client,
        name="USD Account",
        currency="USD",
    )

    create_test_account(
        client,
        name="EUR Account",
        currency="EUR",
    )

    with get_db_connection(app) as connection:
        accounts = connection.execute(
            """
            SELECT currency
            FROM accounts
            WHERE user_id = ?
            ORDER BY currency
            """,
            (app.config["TEST_USER_ID"],),
        ).fetchall()

    currencies = [account["currency"] for account in accounts]

    assert "USD" in currencies
    assert "EUR" in currencies


def test_transaction_uses_account_currency(client, app):
    create_test_account(
        client,
        name="Euro Account",
        currency="EUR",
    )

    account_id = get_account_id(app, "Euro Account")
    category_id = get_category_id(app, "Food")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": "Euro purchase",
            "amount": "25.00",
            "type": "expense",
            "transaction_date": "2026-01-20",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT currency
            FROM transactions
            WHERE description = ?
              AND user_id = ?
            """,
            ("Euro purchase", app.config["TEST_USER_ID"]),
        ).fetchone()

    assert transaction is not None
    assert transaction["currency"] == "EUR"


# ==================================================
# 9. REPORTS AND EXPORT TESTS
# ==================================================

def test_reports_page_loads(client):
    response = client.get("/reports")

    assert response.status_code == 200


def test_transactions_page_loads(client):
    response = client.get("/transactions")

    assert response.status_code == 200


def test_budgets_page_loads(client):
    response = client.get("/budgets")

    assert response.status_code == 200


def test_categories_page_loads(client):
    response = client.get("/categories")

    assert response.status_code == 200


def test_csv_export_returns_csv(client):
    response = client.get("/transactions/export")

    assert response.status_code == 200
    assert "text/csv" in response.headers["Content-Type"]
    assert (
        "attachment; filename=personal_finance_transactions.csv"
        in response.headers["Content-Disposition"]
    )


# ==================================================
# 10. USER DATA ISOLATION TESTS
# ==================================================

def test_user_cannot_access_another_users_account(app, client):
    database_path = app.config["DATABASE"]

    # Create a second user in the same database.
    second_user_id = create_user(
        "second@example.com",
        "another-test-password-hash",
        database_path,
    )

    # Create an account owned by the second user.
    with get_db_connection(app) as connection:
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
                second_user_id,
                "Private Account",
                "bank",
                "USD",
                "1000.00",
            ),
        )

        second_account_id = cursor.lastrowid

    # The first user must not be able to edit the second user's account.
    response = client.get(
        f"/accounts/{second_account_id}/edit"
    )

    assert response.status_code == 404


def test_user_only_sees_own_accounts(app, client):
    database_path = app.config["DATABASE"]

    second_user_id = create_user(
        "another@example.com",
        "another-test-password-hash",
        database_path,
    )

    with get_db_connection(app) as connection:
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
                second_user_id,
                "Other User Account",
                "bank",
                "USD",
                "500.00",
            ),
        )

    response = client.get("/accounts")

    assert response.status_code == 200
    assert b"Other User Account" not in response.data
