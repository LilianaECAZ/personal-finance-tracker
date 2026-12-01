
"""
Personal Finance Tracker
Flask application and web routes.

Features:
- Financial accounts
- Income and expense transactions
- Multiple currencies
- Monthly budgets
- Financial dashboard
- Input validation using Decimal
"""

import os
import re
import sqlite3

from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)

from src.database import (
    DEFAULT_DB,
    database_connection,
    init_db,
)


# ==================================================
# 1. APPLICATION CONFIGURATION
# ==================================================

ACCOUNT_TYPES = {
    "cash",
    "bank",
    "savings",
    "credit_card",
    "other",
}


def create_app(test_config=None):
    """Create and configure the Flask application."""

    app = Flask(__name__)

    app.config.from_mapping(
        SECRET_KEY=os.environ.get(
            "SECRET_KEY",
            "development-key-change-before-deployment",
        ),
        DATABASE=str(DEFAULT_DB),
    )

    if test_config:
        app.config.update(test_config)

    # Initialise the selected database.
    init_db(app.config["DATABASE"])

    # ==================================================
    # 2. VALIDATION HELPERS
    # ==================================================

    def validate_amount(raw_amount):
        """
        Validate a positive monetary amount using Decimal.

        Returns a normalised decimal string or raises ValueError.
        """

        try:
            amount = Decimal(str(raw_amount).strip())

        except (InvalidOperation, ValueError):
            raise ValueError("Enter a valid monetary amount.")

        if not amount.is_finite() or amount <= 0:
            raise ValueError("The amount must be greater than zero.")

        # Avoid scientific notation when storing the amount.
        return format(amount, "f")

    def validate_currency(raw_currency):
        """Validate a three-letter uppercase currency code."""

        currency = str(raw_currency).strip().upper()

        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError(
                "Currency must be a three-letter code, such as USD or EUR."
            )

        return currency

    def validate_date(raw_date):
        """Validate a calendar date in YYYY-MM-DD format."""

        try:
            parsed_date = date.fromisoformat(str(raw_date).strip())

        except ValueError:
            raise ValueError("Enter a valid date.")

        return parsed_date.isoformat()

    def validate_month(raw_month):
        """Validate a budget month in YYYY-MM format."""

        value = str(raw_month).strip()

        try:
            parsed_month = datetime.strptime(value, "%Y-%m")

        except ValueError:
            raise ValueError("Enter a valid budget month.")

        if parsed_month.strftime("%Y-%m") != value:
            raise ValueError("Enter the month in YYYY-MM format.")

        return value

    def get_form_integer(field_name):
        """Read a positive integer from a submitted form."""

        try:
            value = int(request.form.get(field_name, ""))

        except (TypeError, ValueError):
            raise ValueError(f"Invalid {field_name.replace('_', ' ')}.")

        if value <= 0:
            raise ValueError(f"Invalid {field_name.replace('_', ' ')}.")

        return value

    # ==================================================
    # 3. DASHBOARD
    # ==================================================

    @app.route("/")
    def dashboard():
        """Display the financial dashboard."""

        current_month = date.today().strftime("%Y-%m")

        with database_connection(app.config["DATABASE"]) as connection:

            accounts = connection.execute(
                """
                SELECT
                    account_id,
                    name,
                    account_type,
                    currency,
                    opening_balance
                FROM accounts
                WHERE is_active = 1
                ORDER BY name
                """
            ).fetchall()

            categories = connection.execute(
                """
                SELECT category_id, name, type
                FROM categories
                ORDER BY type, name
                """
            ).fetchall()

            transactions = connection.execute(
                """
                SELECT
                    t.transaction_id,
                    t.description,
                    t.amount,
                    t.currency,
                    t.type,
                    t.transaction_date,
                    t.notes,
                    a.name AS account_name,
                    c.name AS category_name
                FROM transactions t
                JOIN accounts a
                    ON t.account_id = a.account_id
                JOIN categories c
                    ON t.category_id = c.category_id
                ORDER BY t.transaction_date DESC,
                         t.transaction_id DESC
                LIMIT 20
                """
            ).fetchall()

            budget_rows = connection.execute(
                """
                SELECT
                    b.budget_id,
                    b.category_id,
                    b.amount_limit,
                    b.currency,
                    b.month,
                    c.name AS category_name
                FROM budgets b
                JOIN categories c
                    ON b.category_id = c.category_id
                WHERE b.month = ?
                ORDER BY c.name
                """,
                (current_month,),
            ).fetchall()

            month_transactions = connection.execute(
                """
                SELECT category_id, amount, currency
                FROM transactions
                WHERE type = 'expense'
                  AND substr(transaction_date, 1, 7) = ?
                """,
                (current_month,),
            ).fetchall()

            summary_rows = connection.execute(
                """
                SELECT amount, currency, type
                FROM transactions
                """
            ).fetchall()

        # Calculate totals separately for each currency.
        # Never add amounts in different currencies together.

        summary = {}

        #for transaction in transactions:
        for transaction in summary_rows:
            currency = transaction["currency"]

            if currency not in summary:
                summary[currency] = {
                    "income": Decimal("0"),
                    "expenses": Decimal("0"),
                }

            amount = Decimal(transaction["amount"])

            if transaction["type"] == "income":
                summary[currency]["income"] += amount
            else:
                summary[currency]["expenses"] += amount

        for currency, values in summary.items():
            values["balance_change"] = (
                values["income"] - values["expenses"]
            )

        # Calculate spending against each monthly budget.
        spending = {}

        for transaction in month_transactions:
            key = (
                transaction["category_id"],
                transaction["currency"],
            )

            spending[key] = (
                spending.get(key, Decimal("0"))
                + Decimal(transaction["amount"])
            )

        budgets = []

        for budget in budget_rows:
            key = (
                budget["category_id"],
                budget["currency"],
            )

            limit = Decimal(budget["amount_limit"])
            spent = spending.get(key, Decimal("0"))

            budgets.append({
                "budget_id": budget["budget_id"],
                "category_name": budget["category_name"],
                "currency": budget["currency"],
                "month": budget["month"],
                "limit": limit,
                "spent": spent,
                "remaining": limit - spent,
                "percentage": min(
                    float(spent / limit * 100),
                    100.0,
                ),
            })

        return render_template(
            "index.html",
            accounts=accounts,
            categories=categories,
            transactions=transactions,
            summary=summary,
            budgets=budgets,
            current_month=current_month,
            today=date.today().isoformat(),
        )

    # ==================================================
    # 4. CREATE FINANCIAL ACCOUNT
    # ==================================================

    @app.route("/accounts", methods=["POST"])
    def create_account():
        """Create a financial account."""

        try:
            name = request.form.get("name", "").strip()
            account_type = request.form.get(
                "account_type", ""
            ).strip()

            currency = validate_currency(
                request.form.get("currency", "")
            )

            opening_balance = request.form.get(
                "opening_balance", "0"
            ).strip()

            # Opening balance may be zero or positive.
            try:
                opening_value = Decimal(opening_balance)

            except (InvalidOperation, ValueError):
                raise ValueError("Enter a valid opening balance.")

            #if not opening_value.is_finite():
            #    raise ValueError("Enter a valid opening balance.")

            if not opening_value.is_finite():
                raise ValueError("Enter a valid opening balance.")

            if opening_value < 0:
                raise ValueError("Opening balance cannot be negative.")

            if len(name) < 2 or len(name) > 80:
                raise ValueError(
                    "Account name must contain between 2 and 80 characters."
                )

            if account_type not in ACCOUNT_TYPES:
                raise ValueError("Select a valid account type.")

            with database_connection(
                app.config["DATABASE"]
            ) as connection:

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
                    (
                        name,
                        account_type,
                        currency,
                        format(opening_value, "f"),
                    ),
                )

            flash("Account created successfully.", "success")

        except ValueError as error:
            flash(str(error), "error")

        except sqlite3.IntegrityError:
            flash(
                "An account with this name and currency already exists.",
                "error",
            )

        return redirect(url_for("dashboard"))

    # ==================================================
    # 5. CREATE INCOME OR EXPENSE TRANSACTION
    # ==================================================

    @app.route("/transactions", methods=["POST"])
    def create_transaction():
        """Register a financial transaction."""

        try:
            account_id = get_form_integer("account_id")
            category_id = get_form_integer("category_id")

            description = request.form.get(
                "description", ""
            ).strip()

            transaction_type = request.form.get(
                "type", ""
            ).strip()

            amount = validate_amount(
                request.form.get("amount", "")
            )

            transaction_date = validate_date(
                request.form.get("transaction_date", "")
            )

            notes = request.form.get("notes", "").strip()

            if not description or len(description) > 120:
                raise ValueError(
                    "Description is required and must not exceed 120 characters."
                )

            if transaction_type not in {"income", "expense"}:
                raise ValueError("Select income or expense.")

            if len(notes) > 500:
                raise ValueError("Notes must not exceed 500 characters.")

            with database_connection(
                app.config["DATABASE"]
            ) as connection:

                account = connection.execute(
                    """
                    SELECT currency
                    FROM accounts
                    WHERE account_id = ?
                      AND is_active = 1
                    """,
                    (account_id,),
                ).fetchone()

                if account is None:
                    raise ValueError(
                        "Select an existing active account."
                    )

                category = connection.execute(
                    """
                    SELECT type
                    FROM categories
                    WHERE category_id = ?
                    """,
                    (category_id,),
                ).fetchone()

                if category is None:
                    raise ValueError("Select a valid category.")

                if category["type"] != transaction_type:
                    raise ValueError(
                        "The category must match the transaction type."
                    )

                connection.execute(
                    """
                    INSERT INTO transactions (
                        account_id,
                        category_id,
                        description,
                        amount,
                        currency,
                        type,
                        transaction_date,
                        notes
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        account_id,
                        category_id,
                        description,
                        amount,
                        account["currency"],
                        transaction_type,
                        transaction_date,
                        notes or None,
                    ),
                )

            flash("Transaction registered successfully.", "success")

        except ValueError as error:
            flash(str(error), "error")

        except sqlite3.IntegrityError as error:
            flash(
                f"Transaction could not be saved: {error}",
                "error",
            )

        return redirect(url_for("dashboard"))

    # ==================================================
    # 6. CREATE OR UPDATE MONTHLY BUDGET
    # ==================================================

    @app.route("/budgets", methods=["POST"])
    def create_budget():
        """Create or update a monthly expense budget."""

        try:
            category_id = get_form_integer("category_id")

            amount_limit = validate_amount(
                request.form.get("amount_limit", "")
            )

            currency = validate_currency(
                request.form.get("currency", "")
            )

            month = validate_month(
                request.form.get("month", "")
            )

            with database_connection(
                app.config["DATABASE"]
            ) as connection:

                category = connection.execute(
                    """
                    SELECT type
                    FROM categories
                    WHERE category_id = ?
                    """,
                    (category_id,),
                ).fetchone()

                if category is None or category["type"] != "expense":
                    raise ValueError(
                        "Budgets must use an existing expense category."
                    )

                connection.execute(
                    """
                    INSERT INTO budgets (
                        category_id,
                        amount_limit,
                        currency,
                        month
                    )
                    VALUES (?, ?, ?, ?)

                    ON CONFLICT(category_id, month, currency)
                    DO UPDATE SET
                        amount_limit = excluded.amount_limit
                    """,
                    (
                        category_id,
                        amount_limit,
                        currency,
                        month,
                    ),
                )

            flash("Budget saved successfully.", "success")

        except ValueError as error:
            flash(str(error), "error")

        except sqlite3.IntegrityError as error:
            flash(f"Budget could not be saved: {error}", "error")

        return redirect(url_for("dashboard"))

    # ==================================================
    # 7. APPLICATION HEALTH CHECK
    # ==================================================

    @app.route("/health")
    def health():
        """Check whether the application and database are available."""

        try:
            with database_connection(
                app.config["DATABASE"]
            ) as connection:

                connection.execute("SELECT 1").fetchone()

            return {
                "status": "healthy",
                "database": "connected",
            }, 200

        except sqlite3.Error:
            return {
                "status": "unhealthy",
                "database": "unavailable",
            }, 503

    return app


# ==================================================
# 8. APPLICATION ENTRY POINT
# ==================================================

app = create_app()


if __name__ == "__main__":
    app.run(debug=True)
