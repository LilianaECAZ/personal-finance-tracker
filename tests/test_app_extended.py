
import sqlite3
from contextlib import contextmanager

import pytest
from werkzeug.security import generate_password_hash

from src.app import create_app
from src.database import create_user


# ==================================================
# 1. ISOLATED TEST FIXTURES
# ==================================================

@pytest.fixture
def app(tmp_path):
    database_path = tmp_path / "extended_test_finance.db"

    application = create_app({
        "TESTING": True,
        "DATABASE": str(database_path),
        "SECRET_KEY": "extended-test-secret",
        "WTF_CSRF_ENABLED": False,
    })

    user_id = create_user(
        "extended@example.com",
        generate_password_hash("TestPassword123!"),
        str(database_path),
    )

    application.config["TEST_USER_ID"] = user_id

    yield application


@pytest.fixture
def client(app):
    test_client = app.test_client()

    with test_client.session_transaction() as session:
        session["user_id"] = app.config["TEST_USER_ID"]
        session.permanent = True

    return test_client


@contextmanager
def db_connection(app):
    connection = sqlite3.connect(app.config["DATABASE"])
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")

    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_category_id(app, name):
    with db_connection(app) as connection:
        row = connection.execute(
            """
            SELECT category_id
            FROM categories
            WHERE name = ? AND user_id = ?
            """,
            (name, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert row is not None, f"Category not found: {name}"
    return row["category_id"]


def create_account(client, name="Test Account", currency="USD"):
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


def get_account_id(app, name="Test Account"):
    with db_connection(app) as connection:
        row = connection.execute(
            """
            SELECT account_id
            FROM accounts
            WHERE name = ? AND user_id = ?
            """,
            (name, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert row is not None, f"Account not found: {name}"
    return row["account_id"]


def create_transaction(client, app, description="Test expense"):
    create_account(client)

    account_id = get_account_id(app)
    category_id = get_category_id(app, "Food")

    response = client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": description,
            "amount": "50.00",
            "type": "expense",
            "transaction_date": "2026-01-15",
            "notes": "Test transaction",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        row = connection.execute(
            """
            SELECT transaction_id
            FROM transactions
            WHERE description = ? AND user_id = ?
            """,
            (description, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert row is not None
    return row["transaction_id"]


# ==================================================
# 2. LOGIN TESTS
# ==================================================

def test_login_with_valid_credentials(app):
    client = app.test_client()

    response = client.post(
        "/login",
        data={
            "email": "extended@example.com",
            "password": "TestPassword123!",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Personal Finance Tracker" in response.data


def test_login_rejects_incorrect_password(app):
    client = app.test_client()

    response = client.post(
        "/login",
        data={
            "email": "extended@example.com",
            "password": "WrongPassword123!",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with client.session_transaction() as session:
        assert "user_id" not in session


def test_login_rejects_unknown_email(app):
    client = app.test_client()

    response = client.post(
        "/login",
        data={
            "email": "unknown@example.com",
            "password": "TestPassword123!",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with client.session_transaction() as session:
        assert "user_id" not in session


# ==================================================
# 3. ACCOUNT EDITING TESTS
# ==================================================

def test_account_edit_page_loads(client, app):
    create_account(client)
    account_id = get_account_id(app)

    response = client.get(f"/accounts/{account_id}/edit")

    assert response.status_code == 200


def test_account_can_be_edited(client, app):
    create_account(client)
    account_id = get_account_id(app)

    response = client.post(
        f"/accounts/{account_id}/edit",
        data={
            "name": "Updated Account",
            "account_type": "savings",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT name, account_type
            FROM accounts
            WHERE account_id = ? AND user_id = ?
            """,
            (account_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert account["name"] == "Updated Account"
    assert account["account_type"] == "savings"


def test_account_edit_rejects_invalid_name(client, app):
    create_account(client)
    account_id = get_account_id(app)

    response = client.post(
        f"/accounts/{account_id}/edit",
        data={
            "name": "A",
            "account_type": "bank",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT name
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

    assert account["name"] == "Test Account"


def test_account_edit_rejects_invalid_account_type(client, app):
    create_account(client)
    account_id = get_account_id(app)

    response = client.post(
        f"/accounts/{account_id}/edit",
        data={
            "name": "Test Account",
            "account_type": "invalid_type",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT account_type
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

    assert account["account_type"] == "bank"


# ==================================================
# 4. ACCOUNT ACTIVATION TESTS
# ==================================================

def test_account_can_be_deactivated(client, app):
    create_account(client)
    account_id = get_account_id(app)

    response = client.post(
        f"/accounts/{account_id}/deactivate",
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT is_active
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

    assert account["is_active"] == 0


def test_account_can_be_reactivated(client, app):
    create_account(client)
    account_id = get_account_id(app)

    client.post(f"/accounts/{account_id}/deactivate")

    response = client.post(
        f"/accounts/{account_id}/activate",
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        account = connection.execute(
            """
            SELECT is_active
            FROM accounts
            WHERE account_id = ?
            """,
            (account_id,),
        ).fetchone()

    assert account["is_active"] == 1


# ==================================================
# 5. TRANSACTION EDITING TESTS
# ==================================================

def test_transaction_edit_page_loads(client, app):
    transaction_id = create_transaction(client, app)

    response = client.get(
        f"/transactions/{transaction_id}/edit"
    )

    assert response.status_code == 200


def test_transaction_can_be_edited(client, app):
    transaction_id = create_transaction(client, app)
    account_id = get_account_id(app)
    category_id = get_category_id(app, "Food")

    response = client.post(
        f"/transactions/{transaction_id}/edit",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": "Updated groceries",
            "amount": "75.25",
            "type": "expense",
            "transaction_date": "2026-01-20",
            "notes": "Updated notes",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT description, amount, transaction_date, notes
            FROM transactions
            WHERE transaction_id = ? AND user_id = ?
            """,
            (transaction_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert transaction["description"] == "Updated groceries"
    assert transaction["amount"] == "75.25"
    assert transaction["transaction_date"] == "2026-01-20"
    assert transaction["notes"] == "Updated notes"


def test_transaction_edit_rejects_negative_amount(client, app):
    transaction_id = create_transaction(client, app)
    account_id = get_account_id(app)
    category_id = get_category_id(app, "Food")

    response = client.post(
        f"/transactions/{transaction_id}/edit",
        data={
            "account_id": str(account_id),
            "category_id": str(category_id),
            "description": "Invalid update",
            "amount": "-10.00",
            "type": "expense",
            "transaction_date": "2026-01-20",
            "notes": "",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT description, amount
            FROM transactions
            WHERE transaction_id = ?
            """,
            (transaction_id,),
        ).fetchone()

    assert transaction["description"] == "Test expense"
    assert transaction["amount"] == "50.00"


# ==================================================
# 6. TRANSACTION DELETION TESTS
# ==================================================

def test_transaction_can_be_deleted(client, app):
    transaction_id = create_transaction(client, app)

    response = client.post(
        f"/transactions/{transaction_id}/delete",
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        transaction = connection.execute(
            """
            SELECT transaction_id
            FROM transactions
            WHERE transaction_id = ? AND user_id = ?
            """,
            (transaction_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert transaction is None


# ==================================================
# 7. TRANSACTION FILTER TESTS
# ==================================================

def test_transactions_can_be_filtered_by_type(client, app):
    create_account(client)

    account_id = get_account_id(app)
    expense_category_id = get_category_id(app, "Food")
    income_category_id = get_category_id(app, "Salary")

    client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(expense_category_id),
            "description": "Filter expense",
            "amount": "20.00",
            "type": "expense",
            "transaction_date": "2026-01-10",
            "notes": "",
        },
        follow_redirects=True,
    )

    client.post(
        "/transactions",
        data={
            "account_id": str(account_id),
            "category_id": str(income_category_id),
            "description": "Filter income",
            "amount": "100.00",
            "type": "income",
            "transaction_date": "2026-01-11",
            "notes": "",
        },
        follow_redirects=True,
    )

    response = client.get("/transactions?type=expense")

    assert response.status_code == 200
    assert b"Filter expense" in response.data
    assert b"Filter income" not in response.data


def test_transactions_can_be_filtered_by_date(client, app):
    create_account(client)

    account_id = get_account_id(app)
    category_id = get_category_id(app, "Food")

    for description, date in [
        ("January transaction", "2026-01-10"),
        ("February transaction", "2026-02-10"),
    ]:
        client.post(
            "/transactions",
            data={
                "account_id": str(account_id),
                "category_id": str(category_id),
                "description": description,
                "amount": "10.00",
                "type": "expense",
                "transaction_date": date,
                "notes": "",
            },
            follow_redirects=True,
        )

    response = client.get(
        "/transactions?start_date=2026-01-01&end_date=2026-01-31"
    )

    assert response.status_code == 200
    assert b"January transaction" in response.data
    assert b"February transaction" not in response.data


# ==================================================
# 8. BUDGET VALIDATION AND UPDATE TESTS
# ==================================================

def test_budget_rejects_negative_amount(client, app):
    category_id = get_category_id(app, "Food")

    response = client.post(
        "/budgets",
        data={
            "category_id": str(category_id),
            "amount_limit": "-100.00",
            "currency": "USD",
            "month": "2026-01",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        budget = connection.execute(
            """
            SELECT budget_id
            FROM budgets
            WHERE category_id = ? AND user_id = ?
            """,
            (category_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert budget is None


def test_budget_rejects_invalid_month(client, app):
    category_id = get_category_id(app, "Food")

    response = client.post(
        "/budgets",
        data={
            "category_id": str(category_id),
            "amount_limit": "100.00",
            "currency": "USD",
            "month": "2026-13",
        },
        follow_redirects=True,
    )

    assert response.status_code == 200

    with db_connection(app) as connection:
        budget = connection.execute(
            """
            SELECT budget_id
            FROM budgets
            WHERE category_id = ? AND user_id = ?
            """,
            (category_id, app.config["TEST_USER_ID"]),
        ).fetchone()

    assert budget is None


def test_existing_budget_is_updated(client, app):
    category_id = get_category_id(app, "Food")

    for amount in ("300.00", "450.00"):
        response = client.post(
            "/budgets",
            data={
                "category_id": str(category_id),
                "amount_limit": amount,
                "currency": "USD",
                "month": "2026-01",
            },
            follow_redirects=True,
        )

        assert response.status_code == 200

    with db_connection(app) as connection:
        budgets = connection.execute(
            """
            SELECT amount_limit
            FROM budgets
            WHERE category_id = ?
              AND month = ?
              AND currency = ?
              AND user_id = ?
            """,
            (
                category_id,
                "2026-01",
                "USD",
                app.config["TEST_USER_ID"],
            ),
        ).fetchall()

    assert len(budgets) == 1
    assert budgets[0]["amount_limit"] == "450.00"


# ==================================================
# 9. REPORT FILTER TEST
# ==================================================

def test_reports_accept_date_filters(client):
    response = client.get(
        "/reports?start_date=2026-01-01&end_date=2026-01-31"
    )

    assert response.status_code == 200
