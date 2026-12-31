# from flask import Flask
# from db import get_connection
# app = Flask(__name__)
# @app.route("/")
# def home():
#     return "Smart Expense Tracker"

# if __name__ =="__main__":
#     app.run(debug=True)
import csv
import io
import heapq
from flask import Flask,render_template, request, redirect, url_for,session,Response
from werkzeug.security import generate_password_hash,check_password_hash
from db import get_connection
app=Flask(__name__)
app.secret_key="smart_expense_secret"
@app.route("/")
def home():
    return "Smart Expense Tracker"
@app.route("/test-db")
def test_db():
    connection= get_connection()
    connection.close()
    return"Database Connected"

@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        name = request.form["name"]
        email = request.form["email"]
        password = generate_password_hash(request.form["password"])

        connection = get_connection()
        cursor = connection.cursor()

        try:
            cursor.execute(
                "INSERT INTO users (name, email, password) VALUES (%s, %s, %s)",
                (name, email, password)
            )
            connection.commit()
            return "Registration Successful"
        except Exception:
            connection.rollback()
            return "Email already exists"
        finally:
            cursor.close()
            connection.close()

    return render_template("register.html")

@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form["email"]
        password = request.form["password"]

        connection = get_connection()
        cursor = connection.cursor()
        cursor.execute(
            "SELECT id, name, email, password FROM users WHERE email = %s",
            (email,)
        )
        user = cursor.fetchone()
        cursor.close()
        connection.close()

        if user and check_password_hash(user[3], password):
            session["user_id"] = user[0]
            session["user_name"] = user[1]
            return redirect(url_for("dashboard"))

        return "Invalid email or password"

    return render_template("login.html")

@app.route("/dashboard")
def dashboard():
    if "user_id" not in session:
        return redirect(url_for("login"))

    search = request.args.get("search", "").strip()
    selected_category = request.args.get("category_id", "").strip()

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM expenses WHERE user_id = %s",
        (session["user_id"],)
    )
    total_expenses = cursor.fetchone()[0]
    

    cursor.execute(
        "SELECT id, name FROM categories WHERE user_id = %s",
        (session["user_id"],)
    )
    categories = cursor.fetchall()

    query = """
        SELECT expenses.id, expenses.title, categories.name,
               expenses.amount, expenses.expense_date, expenses.note
        FROM expenses
        JOIN categories ON expenses.category_id = categories.id
        WHERE expenses.user_id = %s
    """
    values = [session["user_id"]]

    if search:
        query += """
            AND (
                expenses.title LIKE %s
                OR categories.name LIKE %s
                OR expenses.note LIKE %s
            )
        """
        values.extend([f"%{search}%", f"%{search}%", f"%{search}%"])

    if selected_category:
        query += " AND expenses.category_id = %s"
        values.append(selected_category)

    sort = request.args.get("sort", "date_desc")

    sort_options = {
        "date_desc": "expenses.expense_date DESC, expenses.id DESC",
        "date_asc": "expenses.expense_date ASC, expenses.id ASC",
        "amount_desc": "expenses.amount DESC",
        "amount_asc": "expenses.amount ASC"
    }

    query += " ORDER BY " + sort_options.get(
        sort,
        sort_options["date_desc"]
    )

    cursor.execute(query, values)
    expenses = cursor.fetchall()

    from datetime import date
    today = date.today()

    cursor.execute(
        """
        SELECT amount FROM budgets
        WHERE user_id = %s AND category_id IS NULL
          AND month = %s AND year = %s
        """,
        (session["user_id"], today.month, today.year)
    )
    budget_row = cursor.fetchone()
    monthly_budget = budget_row[0] if budget_row else 0
    remaining_amount = monthly_budget - total_expenses
    cursor.execute(
        """
        SELECT categories.name, COALESCE(SUM(expenses.amount), 0)
        FROM categories
        LEFT JOIN expenses
            ON expenses.category_id = categories.id
            AND expenses.user_id = %s
        WHERE categories.user_id = %s
        GROUP BY categories.id, categories.name
        """,
        (session["user_id"], session["user_id"])
    )
    category_totals = cursor.fetchall()

    category_chart = {}
    for category_name, category_amount in category_totals:
        category_chart[category_name] = float(category_amount)
   
    top_expenses = heapq.nlargest(
        5,
        expenses,
        key=lambda expense: float(expense[3])
    )
    cursor.close()
    connection.close()

    return render_template(
        "dashboard.html",
        user_name=session["user_name"],
        total_expenses=total_expenses,
        expenses=expenses,
        monthly_budget=monthly_budget,
        remaining_amount=remaining_amount,
        search=search,
        categories=categories,
        selected_category=selected_category,
         category_chart=category_chart,
         top_expenses=top_expenses
    )
   
@app.route("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))

@app.route("/add-expense", methods=["GET", "POST"])
def add_expense():
    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        "SELECT id, name FROM categories WHERE user_id = %s",
        (session["user_id"],)
    )
    categories = cursor.fetchall()

    if not categories:
        default_categories = ["Food", "Travel", "Shopping", "Bills", "Other"]

        for category in default_categories:
            cursor.execute(
                "INSERT INTO categories (user_id, name) VALUES (%s, %s)",
                (session["user_id"], category)
            )

        connection.commit()

        cursor.execute(
            "SELECT id, name FROM categories WHERE user_id = %s",
            (session["user_id"],)
        )
        categories = cursor.fetchall()

    if request.method == "POST":
        title = request.form["title"]
        amount = request.form["amount"]
        category_id = request.form["category_id"]
        expense_date = request.form["expense_date"]
        note = request.form["note"]

        cursor.execute(
            """
            INSERT INTO expenses
            (user_id, category_id, title, amount, expense_date, note)
            VALUES (%s, %s, %s, %s, %s, %s)
            """,
            (
                session["user_id"],
                category_id,
                title,
                amount,
                expense_date,
                note
            )
        )
        connection.commit()
        cursor.close()
        connection.close()

        return redirect(url_for("dashboard"))

    cursor.close()
    connection.close()

    return render_template("add_expense.html", categories=categories)

@app.route("/delete-expense/<int:expense_id>")
def delete_expense(expense_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()
    cursor = connection.cursor()
    cursor.execute(
        "DELETE FROM expenses WHERE id = %s AND user_id = %s",
        (expense_id, session["user_id"])
    )
    connection.commit()
    cursor.close()
    connection.close()

    return redirect(url_for("dashboard"))

@app.route("/edit-expense/<int:expense_id>", methods=["GET", "POST"])
def edit_expense(expense_id):
    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()
    cursor = connection.cursor()

    if request.method == "POST":
        title = request.form["title"]
        amount = request.form["amount"]
        category_id = request.form["category_id"]
        expense_date = request.form["expense_date"]
        note = request.form["note"]

        cursor.execute(
            """
            UPDATE expenses
            SET title = %s, amount = %s, category_id = %s,
                expense_date = %s, note = %s
            WHERE id = %s AND user_id = %s
            """,
            (
                title,
                amount,
                category_id,
                expense_date,
                note,
                expense_id,
                session["user_id"]
            )
        )
        connection.commit()
        cursor.close()
        connection.close()

        return redirect(url_for("dashboard"))

    cursor.execute(
        """
        SELECT id, user_id, title, category_id,
               amount, expense_date, note
        FROM expenses
        WHERE id = %s AND user_id = %s
        """,
        (expense_id, session["user_id"])
    )
    expense = cursor.fetchone()

    cursor.execute(
        "SELECT id, name FROM categories WHERE user_id = %s",
        (session["user_id"],)
    )
    categories = cursor.fetchall()

    cursor.close()
    connection.close()

    return render_template(
        "edit_expense.html",
        expense=expense,
        categories=categories
    )

@app.route("/budget", methods=["GET", "POST"])
def budget():
    if "user_id" not in session:
        return redirect(url_for("login"))

    if request.method == "POST":
        amount = request.form["amount"]

        from datetime import date
        today = date.today()

        connection = get_connection()
        cursor = connection.cursor()

        cursor.execute(
            """
            SELECT id FROM budgets
            WHERE user_id = %s AND category_id IS NULL
              AND month = %s AND year = %s
            """,
            (session["user_id"], today.month, today.year)
        )
        existing_budget = cursor.fetchone()

        if existing_budget:
            cursor.execute(
                "UPDATE budgets SET amount = %s WHERE id = %s",
                (amount, existing_budget[0])
            )
        else:
            cursor.execute(
                """
                INSERT INTO budgets
                (user_id, category_id, month, year, amount)
                VALUES (%s, NULL, %s, %s, %s)
                """,
                (session["user_id"], today.month, today.year, amount)
            )

        connection.commit()
        cursor.close()
        connection.close()

        return redirect(url_for("dashboard"))

    return render_template("budget.html")


@app.route("/export-csv")
def export_csv():
    if "user_id" not in session:
        return redirect(url_for("login"))

    connection = get_connection()
    cursor = connection.cursor()

    cursor.execute(
        """
        SELECT expenses.title, categories.name, expenses.amount,
               expenses.expense_date, expenses.note
        FROM expenses
        JOIN categories ON expenses.category_id = categories.id
        WHERE expenses.user_id = %s
        ORDER BY expenses.expense_date DESC
        """,
        (session["user_id"],)
    )
    expenses = cursor.fetchall()

    cursor.close()
    connection.close()

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Title", "Category", "Amount", "Date", "Note"])

    for expense in expenses:
        writer.writerow(expense)

    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={
            "Content-Disposition":
            "attachment; filename=expenses.csv"
        }
    )

if __name__ == "__main__":
    app.run(debug=True)

