
"""
Personal Finance Tracker
Flask application: authentication, financial management,
dashboard, budgets and reports.
"""

import csv
import io
import os
import re
from decimal import Decimal, InvalidOperation
from datetime import date, datetime
from functools import wraps

from flask import (
    Flask,
    flash,
    redirect,
    render_template,
    request,
    session,
    url_for,
    make_response,
    abort,
)

from flask_wtf.csrf import CSRFProtect
from werkzeug.security import generate_password_hash, check_password_hash

from src.database import (
    DEFAULT_DB,
    database_connection,
    init_db,
    create_user,
    get_user_by_email,
    get_user_by_id,
    get_categories,
    get_accounts,
)


csrf = CSRFProtect()


# ==================================================
# 1. CONSTANTS
# ==================================================

ACCOUNT_TYPES = {
    "cash",
    "bank",
    "savings",
    "credit_card",
    "other",
}

TRANSACTION_TYPES = {"income", "expense"}

EMAIL_PATTERN = re.compile(
    r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
)


# ==================================================
# 2. APPLICATION FACTORY
# ==================================================

def create_app(test_config=None):

    app = Flask(__name__, instance_relative_config=True)

    app.config.update(
        SECRET_KEY=os.environ.get(
            "SECRET_KEY",
            "development-key-change-before-deployment",
        ),

        DATABASE=str(DEFAULT_DB),

        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=(
            os.environ.get("FLASK_ENV") == "production"
        ),

        PERMANENT_SESSION_LIFETIME=1800,

        WTF_CSRF_ENABLED=True,
        WTF_CSRF_TIME_LIMIT=3600,
    )

    if test_config:
        app.config.update(test_config)

    if (
        app.config.get("FLASK_ENV") == "production"
        and app.config["SECRET_KEY"]
        == "development-key-change-before-deployment"
    ):
        raise RuntimeError(
            "A secure SECRET_KEY must be configured in production."
        )

    csrf.init_app(app)

    init_db(app.config["DATABASE"])

    # --------------------------------------------------
    # 3. AUTHENTICATION HELPERS
    # --------------------------------------------------

    def current_user_id():
        return session.get("user_id")

    def login_required(view):

        @wraps(view)
        def wrapped_view(*args, **kwargs):

            if not current_user_id():
                flash(
                    "Please log in to access this page.",
                    "warning",
                )
                return redirect(url_for("login"))

            return view(*args, **kwargs)

        return wrapped_view

    # --------------------------------------------------
    # 4. VALIDATION HELPERS
    # --------------------------------------------------

    def validate_amount(value):

        try:
            amount = Decimal(str(value).strip())

            if not amount.is_finite() or amount <= 0:
                return None

            if amount.as_tuple().exponent < -2:
                return None

            return format(amount, ".2f")

        except (InvalidOperation, ValueError):
            return None

    def validate_nonnegative_amount(value):

        try:
            amount = Decimal(str(value).strip())

            if (
                not amount.is_finite()
                or amount < 0
                or amount.as_tuple().exponent < -2
            ):
                return None

            return format(amount, ".2f")

        except (InvalidOperation, ValueError):
            return None

    def validate_currency(value):

        currency = str(value).strip().upper()

        if not re.fullmatch(r"[A-Z]{3}", currency):
            return None

        return currency

    def validate_date(value):

        try:
            return date.fromisoformat(value)
        except (ValueError, TypeError):
            return None

    def validate_month(value):

        try:
            parsed = datetime.strptime(value, "%Y-%m")
            return parsed.strftime("%Y-%m")
        except (ValueError, TypeError):
            return None

    def get_form_integer(value):

        try:
            return int(value)
        except (ValueError, TypeError):
            return None

    def get_owned_account(connection, account_id, user_id):

        return connection.execute(
            """
            SELECT *
            FROM accounts
            WHERE account_id = ?
              AND user_id = ?
            """,
            (account_id, user_id),
        ).fetchone()

    def get_owned_category(
        connection,
        category_id,
        user_id,
        category_type=None,
    ):

        query = """
            SELECT *
            FROM categories
            WHERE category_id = ?
              AND user_id = ?
        """

        params = [category_id, user_id]

        if category_type:
            query += " AND type = ?"
            params.append(category_type)

        return connection.execute(
            query,
            params,
        ).fetchone()

    # ==================================================
    # 5. PUBLIC ROUTES
    # ==================================================

    @app.route("/")
    def home():

        if current_user_id():
            return redirect(url_for("dashboard"))

        return redirect(url_for("login"))

    # --------------------------------------------------
    # REGISTRATION
    # --------------------------------------------------

    @app.route("/register", methods=["GET", "POST"])
    def register():

        if current_user_id():
            return redirect(url_for("dashboard"))

        if request.method == "POST":

            email = request.form.get(
                "email", ""
            ).strip().lower()

            password = request.form.get(
                "password", ""
            )

            confirm_password = request.form.get(
                "confirm_password", ""
            )

            if not EMAIL_PATTERN.fullmatch(email):
                flash("Please enter a valid email address.", "danger")

            elif len(password) < 8:
                flash(
                    "Password must contain at least 8 characters.",
                    "danger",
                )

            elif len(password) > 128:
                flash("Password is too long.", "danger")

            elif password != confirm_password:
                flash("Passwords do not match.", "danger")

            elif get_user_by_email(
                email,
                app.config["DATABASE"],
            ):
                flash(
                    "An account with this email already exists.",
                    "danger",
                )

            else:

                password_hash = generate_password_hash(password)

                try:
                    create_user(
                        email,
                        password_hash,
                        app.config["DATABASE"],
                    )

                    flash(
                        "Registration successful. Please log in.",
                        "success",
                    )

                    return redirect(url_for("login"))

                except Exception:
                    app.logger.exception(
                        "User registration failed."
                    )

                    flash(
                        "Registration could not be completed.",
                        "danger",
                    )

        return render_template("register.html")

    # --------------------------------------------------
    # LOGIN
    # --------------------------------------------------

    @app.route("/login", methods=["GET", "POST"])
    def login():

        if current_user_id():
            return redirect(url_for("dashboard"))

        if request.method == "POST":

            email = request.form.get(
                "email", ""
            ).strip().lower()

            password = request.form.get(
                "password", ""
            )

            user = get_user_by_email(
                email,
                app.config["DATABASE"],
            )

            if (
                user
                and check_password_hash(
                    user["password_hash"],
                    password,
                )
            ):

                session.clear()

                session["user_id"] = user["user_id"]

                session.permanent = True

                flash("Welcome back!", "success")

                return redirect(url_for("dashboard"))

            flash(
                "Invalid email address or password.",
                "danger",
            )

        return render_template("login.html")

    # --------------------------------------------------
    # LOGOUT
    # --------------------------------------------------

    @app.route("/logout", methods=["POST"])
    @login_required
    def logout():

        session.clear()

        flash("You have logged out successfully.", "success")

        return redirect(url_for("login"))

    # ==================================================
    # 6. DASHBOARD
    # ==================================================

    @app.route("/dashboard")
    @login_required
    def dashboard():

        user_id = current_user_id()

        current_month = date.today().strftime("%Y-%m")

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            accounts = connection.execute(
                """
                SELECT *
                FROM accounts
                WHERE user_id = ?
                  AND is_active = 1
                ORDER BY name
                """,
                (user_id,),
            ).fetchall()

            categories = connection.execute(
                """
                SELECT *
                FROM categories
                WHERE user_id = ?
                ORDER BY type, name
                """,
                (user_id,),
            ).fetchall()

            transactions = connection.execute(
                """
                SELECT
                    t.*,
                    a.name AS account_name,
                    c.name AS category_name
                FROM transactions t
                JOIN accounts a
                  ON t.account_id = a.account_id
                 AND t.user_id = a.user_id
                JOIN categories c
                  ON t.category_id = c.category_id
                 AND t.user_id = c.user_id
                WHERE t.user_id = ?
                ORDER BY t.transaction_date DESC,
                         t.transaction_id DESC
                LIMIT 20
                """,
                (user_id,),
            ).fetchall()

            budgets = connection.execute(
                """
                SELECT
                    b.*,
                    c.name AS category_name,
                    COALESCE(
                        SUM(
                            CASE
                                WHEN t.type = 'expense'
                                THEN CAST(t.amount AS REAL)
                                ELSE 0
                            END
                        ),
                        0
                    ) AS spent
                FROM budgets b
                JOIN categories c
                  ON b.category_id = c.category_id
                 AND b.user_id = c.user_id
                LEFT JOIN transactions t
                  ON t.category_id = b.category_id
                 AND t.user_id = b.user_id
                 AND t.currency = b.currency
                 AND t.type = 'expense'
                 AND substr(t.transaction_date, 1, 7) = b.month
                WHERE b.user_id = ?
                  AND b.month = ?
                GROUP BY b.budget_id
                ORDER BY c.name
                """,
                (user_id, current_month),
            ).fetchall()

            monthly_transactions = connection.execute(
                """
                SELECT type, currency, SUM(CAST(amount AS REAL)) AS total
                FROM transactions
                WHERE user_id = ?
                  AND substr(transaction_date, 1, 7) = ?
                GROUP BY type, currency
                """,
                (user_id, current_month),
            ).fetchall()

            account_totals = connection.execute(
                """
                SELECT
                    currency,
                    SUM(CAST(opening_balance AS REAL)) AS total
                FROM accounts
                WHERE user_id = ?
                  AND is_active = 1
                GROUP BY currency
                """,
                (user_id,),
            ).fetchall()

        # Convert account totals into a dictionary for the dashboard.
        account_totals_by_currency = {
            row["currency"]: Decimal(str(row["total"] or 0))
            for row in account_totals
        }    

        # Keep all totals separated by currency.
        monthly_totals = {}

        for row in monthly_transactions:

            currency = row["currency"]

            if currency not in monthly_totals:
                monthly_totals[currency] = {
                    "income": Decimal("0"),
                    "expense": Decimal("0"),
                }

            monthly_totals[currency][row["type"]] = Decimal(
                str(row["total"] or 0)
            )

        for currency in monthly_totals:

            monthly_totals[currency]["balance"] = (
                monthly_totals[currency]["income"]
                - monthly_totals[currency]["expense"]
            )

        budget_data = []

        for budget in budgets:

            limit = Decimal(budget["amount_limit"])
            spent = Decimal(str(budget["spent"] or 0))

            percentage = (
                (spent / limit) * 100
                if limit > 0
                else Decimal("0")
            )

            budget_data.append({
                **dict(budget),
                "spent": spent,
                "remaining": limit - spent,
                "percentage": round(percentage, 2),
                "exceeded": spent > limit,
                "warning": percentage >= 80,
            })

        return render_template(
            "index.html",
            accounts=accounts,
            categories=categories,
            transactions=transactions,
            budgets=budget_data,
            current_month=current_month,
            monthly_totals=monthly_totals,
            account_totals=account_totals_by_currency,
        )

    # ==================================================
    # 7. ACCOUNT MANAGEMENT
    # ==================================================

    @app.route("/accounts", methods=["GET", "POST"])
    @login_required
    def accounts():

        user_id = current_user_id()

        if request.method == "POST":

            name = request.form.get(
                "name", ""
            ).strip()

            account_type = request.form.get(
                "account_type", ""
            )

            currency = validate_currency(
                request.form.get("currency", "")
            )

            opening_balance = validate_nonnegative_amount(
                request.form.get("opening_balance", "0")
            )

            if not 2 <= len(name) <= 80:
                flash("Account name must contain 2–80 characters.", "danger")

            elif account_type not in ACCOUNT_TYPES:
                flash("Invalid account type.", "danger")

            elif not currency:
                flash("Currency must be a valid three-letter code.", "danger")

            elif opening_balance is None:
                flash("Opening balance must be zero or a positive amount with up to two decimal places.", "danger")

            else:

                try:
                    with database_connection(
                        app.config["DATABASE"]
                    ) as connection:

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
                                name,
                                account_type,
                                currency,
                                opening_balance,
                            ),
                        )

                    flash("Account created successfully.", "success")

                except Exception:
                    flash(
                        "Account name and currency may already exist.",
                        "danger",
                    )

            return redirect(url_for("accounts"))

        account_list = get_accounts(
            user_id,
            app.config["DATABASE"],
        )

        return render_template(
            "accounts.html",
            accounts=account_list,
            account_types=sorted(ACCOUNT_TYPES),
        )

    
    @app.route("/accounts/<int:account_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_account(account_id):
        user_id = current_user_id()

        with database_connection(app.config["DATABASE"]) as connection:
            account = connection.execute(
                """
                SELECT *
                FROM accounts
                WHERE account_id = ? AND user_id = ?
                """,
                (account_id, user_id)
            ).fetchone()

            if account is None:
                abort(404)

            if request.method == "POST":
                name = request.form.get("name", "").strip()
                account_type = request.form.get("account_type", "").strip()

                valid_types = {
                    "cash", "bank", "savings", "credit_card", "other"
                }

                if not 2 <= len(name) <= 80:
                    flash("Account name must contain 2 to 80 characters.", "error")
                elif account_type not in valid_types:
                    flash("Invalid account type.", "error")
                else:
                    try:
                        connection.execute(
                            """
                            UPDATE accounts
                            SET name = ?, account_type = ?
                            WHERE account_id = ? AND user_id = ?
                            """,
                            (name, account_type, account_id, user_id)
                        )
                        flash("Account updated successfully.", "success")
                        return redirect(url_for("accounts"))

                    except Exception:
                        flash("Unable to update account. Check whether its name already exists.", "error")

        return render_template("edit_account.html", account=account)


    @app.route("/accounts/<int:account_id>/deactivate", methods=["POST"])
    @login_required
    def deactivate_account(account_id):
        user_id = current_user_id()

        with database_connection(app.config["DATABASE"]) as connection:
            account = connection.execute(
                """
                SELECT account_id, is_active
                FROM accounts
                WHERE account_id = ? AND user_id = ?
                """,
                (account_id, user_id)
            ).fetchone()

            if account is None:
                abort(404)

            connection.execute(
                """
                UPDATE accounts
                SET is_active = 0
                WHERE account_id = ? AND user_id = ?
                """,
                (account_id, user_id)
            )

        flash("Account deactivated successfully.", "success")
        return redirect(url_for("accounts"))


    @app.route("/accounts/<int:account_id>/activate", methods=["POST"])
    @login_required
    def activate_account(account_id):
        user_id = current_user_id()

        with database_connection(app.config["DATABASE"]) as connection:
            account = connection.execute(
                """
                SELECT account_id
                FROM accounts
                WHERE account_id = ? AND user_id = ?
                """,
                (account_id, user_id)
            ).fetchone()

            if account is None:
                abort(404)

            connection.execute(
                """
                UPDATE accounts
                SET is_active = 1
                WHERE account_id = ? AND user_id = ?
                """,
                (account_id, user_id)
            )

        flash("Account reactivated successfully.", "success")
        return redirect(url_for("accounts"))

    # ==================================================
    # 8. CATEGORY MANAGEMENT
    # ==================================================

    @app.route("/categories", methods=["GET", "POST"])
    @login_required
    def categories():

        user_id = current_user_id()

        if request.method == "POST":

            name = request.form.get(
                "name", ""
            ).strip()

            category_type = request.form.get(
                "type", ""
            )

            if not 2 <= len(name) <= 50:
                flash("Category name must contain 2–50 characters.", "danger")

            elif category_type not in TRANSACTION_TYPES:
                flash("Invalid category type.", "danger")

            else:

                try:
                    with database_connection(
                        app.config["DATABASE"]
                    ) as connection:

                        connection.execute(
                            """
                            INSERT INTO categories (
                                user_id,
                                name,
                                type
                            )
                            VALUES (?, ?, ?)
                            """,
                            (user_id, name, category_type),
                        )

                    flash("Category created successfully.", "success")

                except Exception:
                    flash(
                        "This category already exists.",
                        "danger",
                    )

            return redirect(url_for("categories"))

        category_list = get_categories(
            user_id,
            app.config["DATABASE"],
        )

        return render_template(
            "categories.html",
            categories=category_list,
        )

    # ==================================================
    # 9. TRANSACTION MANAGEMENT
    # ==================================================

    @app.route("/transactions", methods=["GET", "POST"])
    @login_required
    def transactions():

        user_id = current_user_id()

        if request.method == "POST":

            account_id = get_form_integer(
                request.form.get("account_id")
            )

            category_id = get_form_integer(
                request.form.get("category_id")
            )

            description = request.form.get(
                "description", ""
            ).strip()

            amount = validate_amount(
                request.form.get("amount", "")
            )

            transaction_type = request.form.get(
                "type", ""
            )

            transaction_date = validate_date(
                request.form.get("transaction_date", "")
            )

            notes = request.form.get(
                "notes", ""
            ).strip()

            if not account_id or not category_id:
                flash("Select a valid account and category.", "danger")

            elif not description or len(description) > 150:
                flash("Description is required and must not exceed 150 characters.", "danger")

            elif not amount:
                flash("Enter a valid positive amount with up to two decimal places.", "danger")

            elif transaction_type not in TRANSACTION_TYPES:
                flash("Invalid transaction type.", "danger")

            elif not transaction_date:
                flash("Enter a valid transaction date.", "danger")

            elif len(notes) > 500:
                flash("Notes must not exceed 500 characters.", "danger")

            else:

                try:
                    with database_connection(
                        app.config["DATABASE"]
                    ) as connection:

                        account = get_owned_account(
                            connection,
                            account_id,
                            user_id,
                        )

                        category = get_owned_category(
                            connection,
                            category_id,
                            user_id,
                            transaction_type,
                        )

                        if not account or not account["is_active"]:
                            flash("Invalid or inactive account.", "danger")

                        elif not category:
                            flash("Invalid category for this transaction type.", "danger")

                        else:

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
                                    transaction_date,
                                    notes
                                )
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                                """,
                                (
                                    user_id,
                                    account_id,
                                    category_id,
                                    description,
                                    amount,
                                    account["currency"],
                                    transaction_type,
                                    transaction_date.isoformat(),
                                    notes,
                                ),
                            )

                            flash("Transaction recorded successfully.", "success")

                except Exception:
                    app.logger.exception("Transaction creation failed.")
                    flash("Transaction could not be recorded.", "danger")

            return redirect(url_for("transactions"))

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            query = """
                SELECT
                    t.*,
                    a.name AS account_name,
                    c.name AS category_name
                FROM transactions t
                JOIN accounts a
                  ON t.account_id = a.account_id
                 AND t.user_id = a.user_id
                JOIN categories c
                  ON t.category_id = c.category_id
                 AND t.user_id = c.user_id
                WHERE t.user_id = ?
            """

            params = [user_id]

            selected_type = request.args.get("type", "")
            selected_currency = request.args.get("currency", "")
            start_date = request.args.get("start_date", "")
            end_date = request.args.get("end_date", "")

            if selected_type in TRANSACTION_TYPES:
                query += " AND t.type = ?"
                params.append(selected_type)

            if selected_currency:
                query += " AND t.currency = ?"
                params.append(selected_currency.upper())

            if start_date and validate_date(start_date):
                query += " AND t.transaction_date >= ?"
                params.append(start_date)

            if end_date and validate_date(end_date):
                query += " AND t.transaction_date <= ?"
                params.append(end_date)

            query += """
                ORDER BY t.transaction_date DESC,
                         t.transaction_id DESC
            """

            transaction_list = connection.execute(
                query,
                params,
            ).fetchall()

            account_list = connection.execute(
                """
                SELECT *
                FROM accounts
                WHERE user_id = ?
                  AND is_active = 1
                ORDER BY name
                """,
                (user_id,),
            ).fetchall()

            category_list = connection.execute(
                """
                SELECT *
                FROM categories
                WHERE user_id = ?
                ORDER BY type, name
                """,
                (user_id,),
            ).fetchall()

            currencies = connection.execute(
                """
                SELECT DISTINCT currency
                FROM accounts
                WHERE user_id = ?
                ORDER BY currency
                """,
                (user_id,),
            ).fetchall()

            #print("AVAILABLE CURRENCIES:", [row["currency"] for row in currencies])
            print("AVAILABLE CURRENCIES:", [row["currency"] for row in currencies], flush=True)

        return render_template(
            "transactions.html",
            transactions=transaction_list,
            accounts=account_list,
            categories=category_list,
            currencies=currencies,
            selected_type=selected_type,
            selected_currency=selected_currency,
            start_date=start_date,
            end_date=end_date,
            today=date.today().isoformat(),
        )

    # --------------------------------------------------
    # EDIT TRANSACTION
    # --------------------------------------------------

    @app.route(
        "/transactions/<int:transaction_id>/edit",
        methods=["GET", "POST"],
    )
    @login_required
    def edit_transaction(transaction_id):

        user_id = current_user_id()

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            transaction = connection.execute(
                """
                SELECT *
                FROM transactions
                WHERE transaction_id = ?
                  AND user_id = ?
                """,
                (transaction_id, user_id),
            ).fetchone()

            if not transaction:
                abort(404)

            if request.method == "POST":

                account_id = get_form_integer(
                    request.form.get("account_id")
                )

                category_id = get_form_integer(
                    request.form.get("category_id")
                )

                description = request.form.get(
                    "description", ""
                ).strip()

                amount = validate_amount(
                    request.form.get("amount", "")
                )

                transaction_type = request.form.get(
                    "type", ""
                )

                transaction_date = validate_date(
                    request.form.get("transaction_date", "")
                )

                notes = request.form.get(
                    "notes", ""
                ).strip()

                account = (
                    get_owned_account(connection, account_id, user_id)
                    if account_id else None
                )

                category = (
                    get_owned_category(
                        connection,
                        category_id,
                        user_id,
                        transaction_type,
                    )
                    if category_id and transaction_type in TRANSACTION_TYPES
                    else None
                )

                if not account or not account["is_active"]:
                    flash("Invalid or inactive account.", "danger")

                elif not category:
                    flash("Invalid category.", "danger")

                elif not description or len(description) > 150:
                    flash("Enter a valid description.", "danger")

                elif not amount:
                    flash("Enter a valid positive amount.", "danger")

                elif not transaction_date:
                    flash("Enter a valid date.", "danger")

                elif len(notes) > 500:
                    flash("Notes must not exceed 500 characters.", "danger")

                else:

                    connection.execute(
                        """
                        UPDATE transactions
                        SET
                            account_id = ?,
                            category_id = ?,
                            description = ?,
                            amount = ?,
                            currency = ?,
                            type = ?,
                            transaction_date = ?,
                            notes = ?
                        WHERE transaction_id = ?
                          AND user_id = ?
                        """,
                        (
                            account_id,
                            category_id,
                            description,
                            amount,
                            account["currency"],
                            transaction_type,
                            transaction_date.isoformat(),
                            notes,
                            transaction_id,
                            user_id,
                        ),
                    )

                    flash("Transaction updated successfully.", "success")

                return redirect(url_for("transactions"))

            account_list = connection.execute(
                """
                SELECT *
                FROM accounts
                WHERE user_id = ?
                  AND is_active = 1
                ORDER BY name
                """,
                (user_id,),
            ).fetchall()

            category_list = connection.execute(
                """
                SELECT *
                FROM categories
                WHERE user_id = ?
                ORDER BY type, name
                """,
                (user_id,),
            ).fetchall()

        return render_template(
            "edit_transaction.html",
            transaction=transaction,
            accounts=account_list,
            categories=category_list,
        )

    # --------------------------------------------------
    # DELETE TRANSACTION
    # --------------------------------------------------

    @app.route(
        "/transactions/<int:transaction_id>/delete",
        methods=["POST"],
    )
    @login_required
    def delete_transaction(transaction_id):

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            cursor = connection.execute(
                """
                DELETE FROM transactions
                WHERE transaction_id = ?
                  AND user_id = ?
                """,
                (transaction_id, current_user_id()),
            )

            if cursor.rowcount:
                flash("Transaction deleted successfully.", "success")
            else:
                abort(404)

        return redirect(url_for("transactions"))

    # ==================================================
    # 10. BUDGET MANAGEMENT
    # ==================================================

    @app.route("/budgets", methods=["GET", "POST"])
    @login_required
    def budgets():

        user_id = current_user_id()

        if request.method == "POST":

            category_id = get_form_integer(
                request.form.get("category_id")
            )

            amount_limit = validate_amount(
                request.form.get("amount_limit", "")
            )

            currency = validate_currency(
                request.form.get("currency", "")
            )

            month = validate_month(
                request.form.get("month", "")
            )

            if not category_id:
                flash("Select a valid category.", "danger")

            elif not amount_limit:
                flash("Enter a valid positive budget amount.", "danger")

            elif not currency:
                flash("Enter a valid three-letter currency code.", "danger")

            elif not month:
                flash("Enter a valid budget month.", "danger")

            else:

                with database_connection(
                    app.config["DATABASE"]
                ) as connection:

                    category = get_owned_category(
                        connection,
                        category_id,
                        user_id,
                        "expense",
                    )

                    if not category:
                        flash("Budgets must use your expense categories.", "danger")

                    else:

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
                            ON CONFLICT(category_id, month, currency)
                            DO UPDATE SET
                                amount_limit = excluded.amount_limit,
                                updated_at = CURRENT_TIMESTAMP
                            """,
                            (
                                user_id,
                                category_id,
                                amount_limit,
                                currency,
                                month,
                            ),
                        )

                        flash("Budget saved successfully.", "success")

            return redirect(url_for("budgets"))

        selected_month = validate_month(
            request.args.get(
                "month",
                date.today().strftime("%Y-%m"),
            )
        ) or date.today().strftime("%Y-%m")

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            budget_list = connection.execute(
                """
                SELECT
                    b.*,
                    c.name AS category_name,
                    COALESCE(
                        SUM(CAST(t.amount AS REAL)),
                        0
                    ) AS spent
                FROM budgets b
                JOIN categories c
                  ON b.category_id = c.category_id
                 AND b.user_id = c.user_id
                LEFT JOIN transactions t
                  ON t.category_id = b.category_id
                 AND t.user_id = b.user_id
                 AND t.currency = b.currency
                 AND t.type = 'expense'
                 AND substr(t.transaction_date, 1, 7) = b.month
                WHERE b.user_id = ?
                  AND b.month = ?
                GROUP BY b.budget_id
                ORDER BY c.name
                """,
                (user_id, selected_month),
            ).fetchall()

            expense_categories = connection.execute(
                """
                SELECT *
                FROM categories
                WHERE user_id = ?
                  AND type = 'expense'
                ORDER BY name
                """,
                (user_id,),
            ).fetchall()

            currencies = connection.execute(
                """
                SELECT DISTINCT currency
                FROM accounts
                WHERE user_id = ?
                ORDER BY currency
                """,
                (user_id,),
            ).fetchall()

        budget_data = []

        for budget in budget_list:

            limit = Decimal(budget["amount_limit"])
            spent = Decimal(str(budget["spent"] or 0))

            percentage = (
                spent / limit * 100
                if limit
                else Decimal("0")
            )

            budget_data.append({
                **dict(budget),
                "spent": spent,
                "remaining": limit - spent,
                "percentage": round(percentage, 2),
                "warning": percentage >= 80,
                "exceeded": spent > limit,
            })

        return render_template(
            "budgets.html",
            budgets=budget_data,
            categories=expense_categories,
            currencies=currencies,
            selected_month=selected_month,
        )

    # ==================================================
    # 11. FINANCIAL REPORTS
    # ==================================================

    @app.route("/reports")
    @login_required
    def reports():

        user_id = current_user_id()

        start_date = request.args.get("start_date", "")
        end_date = request.args.get("end_date", "")

        # Validate date filters.
        if start_date and not validate_date(start_date):
            start_date = ""

        if end_date and not validate_date(end_date):
            end_date = ""

        type_sums = {}
        category_sums = {}

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            query = """
                SELECT
                    t.type,
                    t.currency,
                    t.amount
                FROM transactions t
                WHERE t.user_id = ?
            """

            params = [user_id]

            if start_date:
                query += " AND t.transaction_date >= ?"
                params.append(start_date)

            if end_date:
                query += " AND t.transaction_date <= ?"
                params.append(end_date)

            rows = connection.execute(
                query,
                params,
            ).fetchall()

            category_query = """
                SELECT
                    c.name AS category_name,
                    t.type,
                    t.currency,
                    t.amount
                FROM transactions t
                JOIN categories c
                  ON t.category_id = c.category_id
                 AND t.user_id = c.user_id
                WHERE t.user_id = ?
            """

            category_params = [user_id]

            if start_date:
                category_query += " AND t.transaction_date >= ?"
                category_params.append(start_date)

            if end_date:
                category_query += " AND t.transaction_date <= ?"
                category_params.append(end_date)

            category_rows = connection.execute(
                category_query,
                category_params,
            ).fetchall()

        # Aggregate amounts using Decimal to avoid floating-point errors.
        for row in rows:

            key = (row["type"], row["currency"])

            type_sums[key] = (
                type_sums.get(key, Decimal("0"))
                + Decimal(row["amount"])
            )

        for row in category_rows:

            key = (
                row["category_name"],
                row["type"],
                row["currency"],
            )

            category_sums[key] = (
                category_sums.get(key, Decimal("0"))
                + Decimal(row["amount"])
            )

        type_totals = [
            {
                "type": transaction_type,
                "currency": currency,
                "total": total,
            }
            for (transaction_type, currency), total
            in sorted(type_sums.items())
        ]

        category_totals = [
            {
                "category_name": category_name,
                "type": transaction_type,
                "currency": currency,
                "total": total,
                "percentage": Decimal("0"),
            }
            for (
                category_name,
                transaction_type,
                currency,
            ), total in sorted(
                category_sums.items(),
                key=lambda item: (
                    item[0][2],
                    item[0][1],
                    -item[1],
                ),
            )
        ]

        # Calculate chart bar widths relative to the largest category
        # within the same currency and transaction type.
        maximums = {}

        for item in category_totals:

            key = (item["currency"], item["type"])

            maximums[key] = max(
                maximums.get(key, Decimal("0")),
                item["total"],
            )

        for item in category_totals:

            key = (item["currency"], item["type"])
            maximum = maximums[key]

            if maximum > 0:
                item["percentage"] = round(
                    item["total"] / maximum * 100,
                    2,
                )

        return render_template(
            "reports.html",
            type_totals=type_totals,
            category_totals=category_totals,
            start_date=start_date,
            end_date=end_date,
        )

    # ==================================================
    # 12. CSV EXPORT
    # ==================================================

    @app.route("/transactions/export")
    @login_required
    def export_transactions():

        output = io.StringIO()

        writer = csv.writer(output)

        writer.writerow([
            "Date",
            "Description",
            "Type",
            "Category",
            "Account",
            "Amount",
            "Currency",
            "Notes",
        ])

        with database_connection(
            app.config["DATABASE"]
        ) as connection:

            rows = connection.execute(
                """
                SELECT
                    t.transaction_date,
                    t.description,
                    t.type,
                    c.name AS category_name,
                    a.name AS account_name,
                    t.amount,
                    t.currency,
                    t.notes
                FROM transactions t
                JOIN categories c
                  ON t.category_id = c.category_id
                 AND t.user_id = c.user_id
                JOIN accounts a
                  ON t.account_id = a.account_id
                 AND t.user_id = a.user_id
                WHERE t.user_id = ?
                ORDER BY t.transaction_date DESC
                """,
                (current_user_id(),),
            ).fetchall()

        for row in rows:
            writer.writerow([
                row["transaction_date"],
                row["description"],
                row["type"],
                row["category_name"],
                row["account_name"],
                row["amount"],
                row["currency"],
                row["notes"] or "",
            ])

        response = make_response(output.getvalue())

        response.headers["Content-Type"] = "text/csv; charset=utf-8"

        response.headers["Content-Disposition"] = (
            "attachment; filename=personal_finance_transactions.csv"
        )

        return response

    # ==================================================
    # 13. HEALTH CHECK
    # ==================================================

    @app.route("/health")
    def health():

        try:
            with database_connection(
                app.config["DATABASE"]
            ) as connection:

                connection.execute(
                    "SELECT 1"
                ).fetchone()

            return {
                "status": "healthy",
                "database": "connected",
            }, 200

        except Exception:

            app.logger.exception("Health check failed.")

            return {
                "status": "unhealthy",
                "database": "unavailable",
            }, 503

    return app


# ==================================================
# 14. APPLICATION ENTRY POINT
# ==================================================

app = create_app()


if __name__ == "__main__":

    app.run(
        host="127.0.0.1",
        port=5000,
        debug=True,
    )
