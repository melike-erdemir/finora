from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
import sqlite3
from pathlib import Path
from datetime import date
from urllib.request import urlopen
import json

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
DB_PATH = DATA_DIR / "Finora.db"

app = Flask(__name__, template_folder="Templates", static_folder="Static")
app.secret_key = "finora-local-secret-key"


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as con:
        con.execute("""
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kind TEXT NOT NULL,
                title TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                tx_date TEXT NOT NULL,
                note TEXT DEFAULT ''
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS investments (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                quantity REAL NOT NULL,
                buy_price REAL NOT NULL,
                current_price REAL NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        con.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)

        con.execute("""
            INSERT OR IGNORE INTO settings(key,value)
            VALUES('currency','TRY')
        """)


def setting(key, default=""):
    with db() as con:
        row = con.execute(
            "SELECT value FROM settings WHERE key=?",
            (key,)
        ).fetchone()

    return row["value"] if row else default


def money(value):
    return f"{value:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


@app.context_processor
def inject_globals():
    return {
        "currency": setting("currency", "TRY"),
        "money": money,
        "today": str(date.today())
    }


@app.route("/")
def index():
    with db() as con:
        income = con.execute(
            "SELECT COALESCE(SUM(amount),0) n FROM transactions WHERE kind='income'"
        ).fetchone()["n"]

        expense = con.execute(
            "SELECT COALESCE(SUM(amount),0) n FROM transactions WHERE kind='expense'"
        ).fetchone()["n"]

        month = date.today().strftime("%Y-%m")

        month_income = con.execute(
            "SELECT COALESCE(SUM(amount),0) n FROM transactions WHERE kind='income' AND substr(tx_date,1,7)=?",
            (month,)
        ).fetchone()["n"]

        month_expense = con.execute(
            "SELECT COALESCE(SUM(amount),0) n FROM transactions WHERE kind='expense' AND substr(tx_date,1,7)=?",
            (month,)
        ).fetchone()["n"]

        recent = con.execute(
            "SELECT * FROM transactions ORDER BY tx_date DESC,id DESC LIMIT 6"
        ).fetchall()

        inv = con.execute(
            "SELECT COALESCE(SUM(quantity*current_price),0) n FROM investments"
        ).fetchone()["n"]

    return render_template(
        "index.html",
        income=income,
        expense=expense,
        balance=income-expense,
        month_income=month_income,
        month_expense=month_expense,
        recent=recent,
        investment_total=inv,
        page="dashboard"
    )


def add_transaction(kind):
    title = request.form.get("title", "").strip()
    category = request.form.get("category", "Diğer").strip()
    amount_text = request.form.get("amount", "0").replace(",", ".")
    tx_date = request.form.get("tx_date", str(date.today()))
    note = request.form.get("note", "").strip()

    try:
        amount = float(amount_text)

        if not title or amount <= 0:
            raise ValueError()

    except ValueError:
        flash("Lütfen geçerli bilgiler gir.", "error")
        return

    with db() as con:
        con.execute("""
            INSERT INTO transactions
            (kind,title,category,amount,tx_date,note)
            VALUES(?,?,?,?,?,?)
        """, (kind, title, category, amount, tx_date, note))

    flash("Kayıt başarıyla eklendi.", "success")


@app.route("/gelir", methods=["GET", "POST"])
def gelir():
    if request.method == "POST":
        add_transaction("income")
        return redirect(url_for("gelir"))

    with db() as con:
        rows = con.execute(
            "SELECT * FROM transactions WHERE kind='income' ORDER BY tx_date DESC,id DESC"
        ).fetchall()

        total = con.execute(
            "SELECT COALESCE(SUM(amount),0) n FROM transactions WHERE kind='income'"
        ).fetchone()["n"]

    return render_template(
        "gelir.html",
        rows=rows,
        total=total,
        page="gelir"
    )


@app.route("/harcama", methods=["GET", "POST"])
def harcama():
    if request.method == "POST":
        add_transaction("expense")
        return redirect(url_for("harcama"))

    with db() as con:
        rows = con.execute(
            "SELECT * FROM transactions WHERE kind='expense' ORDER BY tx_date DESC,id DESC"
        ).fetchall()

        total = con.execute(
            "SELECT COALESCE(SUM(amount),0) n FROM transactions WHERE kind='expense'"
        ).fetchone()["n"]

    return render_template(
        "harcama.html",
        rows=rows,
        total=total,
        page="harcama"
    )


@app.route("/gecmis")
def gecmis():
    kind = request.args.get("kind", "all")

    query = "SELECT * FROM transactions"
    params = []

    if kind in ("income", "expense"):
        query += " WHERE kind=?"
        params.append(kind)

    query += " ORDER BY tx_date DESC,id DESC"

    with db() as con:
        rows = con.execute(query, params).fetchall()

    return render_template(
        "gecmis.html",
        rows=rows,
        selected=kind,
        page="gecmis"
    )


@app.route("/islem-sil/<int:item_id>", methods=["POST"])
def islem_sil(item_id):
    with db() as con:
        con.execute(
            "DELETE FROM transactions WHERE id=?",
            (item_id,)
        )

    flash("İşlem silindi.", "success")

    return redirect(request.referrer or url_for("gecmis"))


@app.route("/yatirim", methods=["GET", "POST"])
def yatirim():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        asset_type = request.form.get("asset_type", "Diğer")

        try:
            quantity = float(request.form.get("quantity", "0").replace(",", "."))
            buy_price = float(request.form.get("buy_price", "0").replace(",", "."))
            current_price = float(request.form.get("current_price", "0").replace(",", "."))

            if not name or quantity <= 0 or buy_price < 0 or current_price < 0:
                raise ValueError()

            with db() as con:
                con.execute("""
                    INSERT INTO investments
                    (name,asset_type,quantity,buy_price,current_price,updated_at)
                    VALUES(?,?,?,?,?,?)
                """, (
                    name,
                    asset_type,
                    quantity,
                    buy_price,
                    current_price,
                    str(date.today())
                ))

            flash("Yatırım eklendi.", "success")

        except ValueError:
            flash("Yatırım bilgilerini kontrol et.", "error")

        return redirect(url_for("yatirim"))

    with db() as con:
        rows = con.execute(
            "SELECT * FROM investments ORDER BY id DESC"
        ).fetchall()

    total = sum(r["quantity"] * r["current_price"] for r in rows)
    cost = sum(r["quantity"] * r["buy_price"] for r in rows)

    return render_template(
        "yatirim.html",
        rows=rows,
        total=total,
        profit=total-cost,
        page="yatirim"
    )


@app.route("/yatirim-sil/<int:item_id>", methods=["POST"])
def yatirim_sil(item_id):
    with db() as con:
        con.execute(
            "DELETE FROM investments WHERE id=?",
            (item_id,)
        )

    flash("Yatırım silindi.", "success")
    return redirect(url_for("yatirim"))


@app.route("/istatistik")
def istatistik():
    with db() as con:
        rows = con.execute("""
            SELECT substr(tx_date,1,7) month,
            SUM(CASE WHEN kind='income' THEN amount ELSE 0 END) income,
            SUM(CASE WHEN kind='expense' THEN amount ELSE 0 END) expense
            FROM transactions
            GROUP BY substr(tx_date,1,7)
            ORDER BY month
        """).fetchall()

        cats = con.execute("""
            SELECT category, SUM(amount) total
            FROM transactions
            WHERE kind='expense'
            GROUP BY category
            ORDER BY total DESC
        """).fetchall()

    return render_template(
        "istatistik.html",
        months=[dict(r) for r in rows],
        categories=[dict(r) for r in cats],
        page="istatistik"
    )


@app.route("/doviz")
def doviz():
    return render_template("doviz.html", page="doviz")


@app.route("/api/rates")
def rates():
    try:
        with urlopen(
            "https://api.frankfurter.app/latest?from=TRY&to=USD,EUR,GBP",
            timeout=6
        ) as response:
            data = json.loads(response.read().decode("utf-8"))

        return jsonify({
            "ok": True,
            "date": data.get("date"),
            "rates": data.get("rates", {})
        })

    except Exception:
        return jsonify({
            "ok": False,
            "message": "Kur servisine şu anda ulaşılamıyor."
        }), 503


@app.route("/ayarlar", methods=["GET", "POST"])
def ayarlar():
    if request.method == "POST":
        cur = request.form.get("currency", "TRY")

        if cur not in ("TRY", "USD", "EUR", "GBP"):
            cur = "TRY"

        with db() as con:
            con.execute(
                "INSERT OR REPLACE INTO settings(key,value) VALUES('currency',?)",
                (cur,)
            )

        flash("Ayarlar kaydedildi.", "success")
        return redirect(url_for("ayarlar"))

    return render_template("ayarlar.html", page="ayarlar")


if __name__ == "__main__":
    init_db()
    app.run(debug=True)