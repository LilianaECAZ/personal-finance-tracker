
import sqlite3
from contextlib import contextmanager
from datetime import date

import pytest

from src.app import create_app


# =========================================================
# TEST FIXTURES AND DATABASE HELPERS
# =========================================================

@pytest.fixture
def app(tmp_path):
    """Create a Flask application with an isolated test database."""
    database_path = tmp_path / "test_finance.db"

    application = create_app({
        "TESTING": True,
        "DATABASE": str(database_path),
        "SECRET_KEY": "test-secret-key",
    })

    yield application


@pytest.fixture
def client(app):
    """Create a Flask test client."""
    return app.test_client()


@contextmanager
def get_db_connection(app):
    """Open and safely close the test database connection."""
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row

    try:
        yield connection
    finally:
        connection.close()


def get_category_id(app, category_name):
    """Retrieve a category using its actual primary key."""
    with get_db_connection(app) as connection:
        category = connection.execute(
            """
            SELECT category_id
            FROM categories
            WHERE name = ?
            """,
            (category_name,),
        ).fetchone()

    assert category is not None, f"Category not found: {category_name}"
    return category["category_id"]


def get_account_id(app, account_name="Main USD Account"):
    """Retrieve an account using its actual primary key."""
    with get_db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT account_id
            FROM accounts
            WHERE name = ?
            """,
            (account_name,),
        ).fetchone()

    assert account is not None, f"Account not found: {account_name}"
    return account["account_id"]


def create_test_account(
    client,
    name="Main USD Account",
    currency="USD",
):
    """Create an account using the actual Flask form field names."""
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


# =========================================================
# 1. DASHBOARD AND APPLICATION HEALTH
# =========================================================

def test_dashboard_loads_successfully(client):
    response = client.get("/")

    assert response.status_code == 200
    assert b"Personal Finance Tracker" in response.data


def test_health_endpoint(client):
    response = client.get("/health")

    assert response.status_code == 200

    data = response.get_json()

    assert data["status"] == "healthy"
    assert data["database"] == "connected"


# =========================================================
# 2. ACCOUNT MANAGEMENT
# =========================================================

def test_create_account_successfully(app, client):
    response = create_test_account(client)

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT account_id, name, account_type,
                   currency, opening_balance
            FROM accounts
            WHERE name = ?
            """,
            ("Main USD Account",),
        ).fetchone()

    assert account is not None
    assert account["account_id"] > 0
    assert account["account_type"] == "bank"
    assert account["currency"] == "USD"
    assert account["opening_balance"] == "1000.00"


def test_account_rejects_invalid_currency(app, client):
    response = client.post(
        "/accounts",
        data={
            "name": "Invalid Currency Account",
            "account_type": "bank",
            "currency": "USDX",
            "opening_balance": "100.00",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM accounts"
        ).fetchone()[0]

    assert count == 0


def test_account_rejects_negative_opening_balance(app, client):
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
        count = connection.execute(
            "SELECT COUNT(*) FROM accounts"
        ).fetchone()[0]

    assert count == 0


def test_account_rejects_invalid_account_type(app, client):
    client.post(
        "/accounts",
        data={
            "name": "Invalid Type Account",
            "account_type": "invalid_type",
            "currency": "USD",
            "opening_balance": "100.00",
        },
        follow_redirects=True,
    )

    with get_db_connection(app) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM accounts"
        ).fetchone()[0]

    assert count == 0


# =========================================================
# 3. INCOME AND EXPENSE TRANSACTIONS
# =========================================================

def test_create_expense_transaction(app, client):
    create_test_account(client)

    account_id = get_account_id(app)
    food_category_id = get_category_id(app, "Food")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(food_category_id),
            "type": "expense",
            "amount": "25.50",
            "description": "Lunch",
            "transaction_date": date.today().isoformat(),
            "notes": "Test expense",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT amount, currency, type, description
            FROM transactions
            WHERE description = ?
            """,
            ("Lunch",),
        ).fetchone()

    assert transaction is not None
    assert transaction["amount"] == "25.50"
    assert transaction["currency"] == "USD"
    assert transaction["type"] == "expense"


def test_create_income_transaction(app, client):
    create_test_account(client)

    account_id = get_account_id(app)
    salary_category_id = get_category_id(app, "Salary")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(salary_category_id),
            "type": "income",
            "amount": "2500.00",
            "description": "Monthly salary",
            "transaction_date": date.today().isoformat(),
            "notes": "",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE description = ?
              AND type = 'income'
            """,
            ("Monthly salary",),
        ).fetchone()[0]

    assert count == 1


def test_transaction_rejects_income_category_for_expense(app, client):
    create_test_account(client)

    account_id = get_account_id(app)
    salary_category_id = get_category_id(app, "Salary")

    client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(salary_category_id),
            "type": "expense",
            "amount": "50.00",
            "description": "Invalid category test",
            "transaction_date": date.today().isoformat(),
            "notes": "",
        },
        follow_redirects=True,
    )

    with get_db_connection(app) as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE description = ?
            """,
            ("Invalid category test",),
        ).fetchone()[0]

    assert count == 0


@pytest.mark.parametrize(
    "invalid_amount",
    ["0", "-10.00", "abc"],
)
def test_transaction_rejects_invalid_amount(
    app,
    client,
    invalid_amount,
):
    create_test_account(client)

    account_id = get_account_id(app)
    food_category_id = get_category_id(app, "Food")

    client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(food_category_id),
            "type": "expense",
            "amount": invalid_amount,
            "description": "Invalid amount test",
            "transaction_date": date.today().isoformat(),
            "notes": "",
        },
        follow_redirects=True,
    )

    with get_db_connection(app) as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE description = ?
            """,
            ("Invalid amount test",),
        ).fetchone()[0]

    assert count == 0


def test_transaction_rejects_invalid_date(app, client):
    create_test_account(client)

    account_id = get_account_id(app)
    food_category_id = get_category_id(app, "Food")

    client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(food_category_id),
            "type": "expense",
            "amount": "20.00",
            "description": "Invalid date test",
            "transaction_date": "not-a-date",
            "notes": "",
        },
        follow_redirects=True,
    )

    with get_db_connection(app) as connection:
        count = connection.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE description = ?
            """,
            ("Invalid date test",),
        ).fetchone()[0]

    assert count == 0


# =========================================================
# 4. MONTHLY BUDGETS
# =========================================================

def test_create_monthly_budget(app, client):
    food_category_id = get_category_id(app, "Food")
    current_month = date.today().strftime("%Y-%m")

    response = client.post(
        "/budgets",
        data={
            "category_id": str(food_category_id),
            "amount_limit": "300.00",
            "currency": "USD",
            "month": current_month,
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with get_db_connection(app) as connection:
        budget = connection.execute(
            """
            SELECT amount_limit, currency, month
            FROM budgets
            WHERE category_id = ?
              AND month = ?
            """,
            (food_category_id, current_month),
        ).fetchone()

    assert budget is not None
    assert budget["amount_limit"] == "300.00"
    assert budget["currency"] == "USD"


def test_budget_updates_existing_budget_instead_of_duplicate(
    app,
    client,
):
    food_category_id = get_category_id(app, "Food")
    current_month = date.today().strftime("%Y-%m")

    budget_data = {
        "category_id": str(food_category_id),
        "amount_limit": "300.00",
        "currency": "USD",
        "month": current_month,
    }

    client.post("/budgets", data=budget_data)

    budget_data["amount_limit"] = "400.00"

    client.post("/budgets", data=budget_data)

    with get_db_connection(app) as connection:
        budgets = connection.execute(
            """
            SELECT amount_limit
            FROM budgets
            WHERE category_id = ?
              AND month = ?
              AND currency = ?
            """,
            (food_category_id, current_month, "USD"),
        ).fetchall()

    assert len(budgets) == 1
    assert budgets[0]["amount_limit"] == "400.00"


def test_budget_rejects_income_category(app, client):
    salary_category_id = get_category_id(app, "Salary")

    client.post(
        "/budgets",
        data={
            "category_id": str(salary_category_id),
            "amount_limit": "500.00",
            "currency": "USD",
            "month": date.today().strftime("%Y-%m"),
        },
        follow_redirects=True,
    )

    with get_db_connection(app) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM budgets"
        ).fetchone()[0]

    assert count == 0


# =========================================================
# 5. MULTI-CURRENCY BEHAVIOUR
# =========================================================

def test_transactions_keep_their_account_currency(app, client):
    create_test_account(client, "USD Account", "USD")
    create_test_account(client, "EUR Account", "EUR")

    food_category_id = get_category_id(app, "Food")

    accounts = [
        ("USD Account", "USD", "10.00"),
        ("EUR Account", "EUR", "20.00"),
    ]

    for account_name, currency, amount in accounts:
        account_id = get_account_id(app, account_name)

        client.post(
            "/transactions",
            data={
                "account_id": str(account_id),
                "category_id": str(food_category_id),
                "type": "expense",
                "amount": amount,
                "description": f"Test expense {currency}",
                "transaction_date": date.today().isoformat(),
                "notes": "",
            },
            follow_redirects=True,
        )

    with get_db_connection(app) as connection:
        currencies = connection.execute(
            """
            SELECT currency
            FROM transactions
            ORDER BY currency
            """
        ).fetchall()

    assert [row["currency"] for row in currencies] == ["EUR", "USD"]
