import os, io, sqlite3, secrets
from urllib.parse import urlsplit
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, flash, session, abort, send_file, jsonify
from werkzeug.security import generate_password_hash, check_password_hash
from flask_wtf.csrf import CSRFProtect, CSRFError
from dotenv import load_dotenv

try:
    import qrcode
except ImportError:
    qrcode = None

BASE_DIR = os.path.abspath(os.path.dirname(__file__))
load_dotenv(os.path.join(BASE_DIR, ".env"))
DB_PATH = os.environ.get("BOOKLOOP_DB") or os.path.join(BASE_DIR, "bookloop.db")
app = Flask(__name__)
# Without BOOKLOOP_SECRET a random key is used, so sign-ins end when the app restarts.
app.secret_key = os.environ.get("BOOKLOOP_SECRET") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_SAMESITE="Lax", BASE_URL=os.environ.get("BASE_URL", ""))
csrf = CSRFProtect(app)

# Approximate demo coordinates. A librarian can correct them on the map page.
DEMO_LOCATIONS = [("Campus Library", 15.8500, 74.5500), ("Student Hub", 15.8512, 74.5514),
                  ("CS Department", 15.8490, 74.5488)]

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn

def init_db():
    conn = db()
    conn.executescript("""
    CREATE TABLE IF NOT EXISTS users (
      id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'student', created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS books (
      id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT NOT NULL, author TEXT NOT NULL,
      category TEXT NOT NULL, description TEXT DEFAULT '', condition TEXT DEFAULT 'Good',
      owner_id INTEGER, source TEXT DEFAULT 'Community', status TEXT DEFAULT 'Available',
      location TEXT DEFAULT 'Campus Library', cover TEXT DEFAULT '', created_at TEXT NOT NULL,
      FOREIGN KEY(owner_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS transactions (
      id INTEGER PRIMARY KEY AUTOINCREMENT, book_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
      kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending', created_at TEXT NOT NULL,
      note TEXT DEFAULT '', FOREIGN KEY(book_id) REFERENCES books(id), FOREIGN KEY(user_id) REFERENCES users(id)
    );
    CREATE TABLE IF NOT EXISTS activity (
      id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, message TEXT NOT NULL, created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS locations (name TEXT PRIMARY KEY, lat REAL NOT NULL, lng REAL NOT NULL);
    """)
    if conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0] == 0:
        conn.executemany("INSERT INTO locations(name,lat,lng) VALUES(?,?,?)", DEMO_LOCATIONS)
    if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
        password = os.environ.get("SEED_PASSWORD", "")
        if len(password) < 8:
            password = secrets.token_urlsafe(12)
            print(f"Generated password for the demo accounts (shown only once): {password}")
        now = datetime.now().isoformat(timespec="minutes")
        conn.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",
                     ("Demo Student","student@bookloop.demo",generate_password_hash(password),"student",now))
        conn.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",
                     ("Demo Librarian","librarian@bookloop.demo",generate_password_hash(password),"librarian",now))
    if conn.execute("SELECT COUNT(*) FROM books").fetchone()[0] == 0:
        samples = [
          ("Atomic Habits","James Clear","Personal Growth","A practical guide to building good habits and breaking bad ones.","Like New","Community","Available","Campus Library","https://covers.openlibrary.org/b/isbn/9780735211292-L.jpg"),
          ("The Alchemist","Paulo Coelho","Fiction","A young shepherd follows his dream and discovers his purpose.","Good","Student Donation","Available","Student Hub","https://covers.openlibrary.org/b/isbn/9780062315007-L.jpg"),
          ("Clean Code","Robert C. Martin","Technology","A handbook of agile software craftsmanship and readable code.","Good","Community","Available","CS Department","https://covers.openlibrary.org/b/isbn/9780132350884-L.jpg"),
          ("Wings of Fire","A. P. J. Abdul Kalam","Biography","The inspiring autobiography of India's former president.","Good","Student Donation","Available","Campus Library","https://covers.openlibrary.org/b/isbn/9788173711466-L.jpg"),
          ("The Psychology of Money","Morgan Housel","Finance","Timeless lessons on wealth, greed and happiness.","Like New","Community","Available","Student Hub","https://covers.openlibrary.org/b/isbn/9780857197689-L.jpg"),
          ("Introduction to Algorithms","Cormen et al.","Technology","A comprehensive introduction to algorithms and problem solving.","Fair","Institution","Available","CS Department","https://covers.openlibrary.org/b/isbn/9780262046305-L.jpg"),
          ("Ikigai","Héctor García","Personal Growth","A short guide to finding purpose and meaning in everyday life.","Good","Community","Available","Campus Library","https://covers.openlibrary.org/b/isbn/9780143130727-L.jpg"),
          ("Sapiens","Yuval Noah Harari","History","A brief history of humankind and the ideas that shaped society.","Good","Student Donation","Available","Student Hub","https://covers.openlibrary.org/b/isbn/9780062316097-L.jpg"),
        ]
        conn.executemany("""INSERT INTO books(title,author,category,description,condition,source,status,location,cover,created_at)
                            VALUES(?,?,?,?,?,?,?,?,?,?)""",
                         [(*b, datetime.now().isoformat(timespec="minutes")) for b in samples])
    conn.commit()
    conn.close()

def current_user():
    if "user_id" not in session: return None
    conn = db()
    user = conn.execute("SELECT id,name,email,role FROM users WHERE id=?", (session["user_id"],)).fetchone()
    conn.close()
    return user

@app.context_processor
def inject_globals():
    return {"current_user": current_user(), "year": datetime.now().year}

def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please sign in to continue.", "info")
            return redirect(url_for("login", next=request.path))
        return fn(*args, **kwargs)
    return wrapper

def librarian_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        u = current_user()
        if not u: return redirect(url_for("login"))
        if u["role"] != "librarian":
            flash("Librarian access is required for that action.", "error")
            return redirect(url_for("dashboard"))
        return fn(*args, **kwargs)
    return wrapper

def log_activity(user_id, message):
    conn = db()
    conn.execute("INSERT INTO activity(user_id,message,created_at) VALUES(?,?,?)",
                 (user_id, message, datetime.now().isoformat(timespec="minutes")))
    conn.commit(); conn.close()

@app.route("/")
def index():
    conn = db()
    featured = conn.execute("SELECT * FROM books WHERE status='Available' ORDER BY id DESC LIMIT 4").fetchall()
    stats = {
      "books": conn.execute("SELECT COUNT(*) FROM books").fetchone()[0],
      "available": conn.execute("SELECT COUNT(*) FROM books WHERE status='Available'").fetchone()[0],
      "members": conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
      "circulations": conn.execute("SELECT COUNT(*) FROM transactions WHERE status IN ('Approved','Completed')").fetchone()[0]
    }
    conn.close()
    return render_template("index.html", featured=featured, stats=stats)

@app.route("/register", methods=["GET","POST"])
def register():
    if request.method == "POST":
        name=request.form.get("name","").strip()
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        if not name or not email or len(password)<8:
            flash("Enter your name, a valid email and a password with at least 8 characters.", "error")
        else:
            conn=db()
            try:
                cur=conn.execute("INSERT INTO users(name,email,password,role,created_at) VALUES(?,?,?,?,?)",
                    (name,email,generate_password_hash(password),"student",datetime.now().isoformat(timespec="minutes")))
                conn.commit(); session["user_id"]=cur.lastrowid
                log_activity(cur.lastrowid, f"{name} joined the Foliora community")
                flash("Welcome to Foliora. Your account is ready!", "success")
                return redirect(url_for("dashboard"))
            except sqlite3.IntegrityError:
                flash("That email is already registered. Please sign in.", "error")
            finally: conn.close()
    return render_template("auth.html", mode="register")

@app.route("/login", methods=["GET","POST"])
def login():
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        password=request.form.get("password","")
        conn=db(); user=conn.execute("SELECT * FROM users WHERE email=?",(email,)).fetchone(); conn.close()
        if user and check_password_hash(user["password"],password):
            session["user_id"]=user["id"]
            flash(f"Welcome back, {user['name'].split()[0]}!", "success")
            target = request.args.get("next", "")
            parts = urlsplit(target)
            local = target.startswith("/") and not target.startswith("//") and "\\" not in target \
                and not parts.scheme and not parts.netloc
            return redirect(target if local else url_for("dashboard"))
        flash("Email or password is incorrect.", "error")
    return render_template("auth.html", mode="login")

@app.route("/logout", methods=["POST"])
def logout():
    session.clear(); flash("You have been signed out.", "info")
    return redirect(url_for("index"))

@app.route("/dashboard")
@login_required
def dashboard():
    u=current_user(); conn=db()
    mine=conn.execute("""SELECT t.*,b.title,b.author,b.cover FROM transactions t JOIN books b ON b.id=t.book_id
                         WHERE t.user_id=? ORDER BY t.id DESC LIMIT 6""",(u["id"],)).fetchall()
    recent=conn.execute("SELECT * FROM activity ORDER BY id DESC LIMIT 5").fetchall()
    stats={
      "my_requests":conn.execute("SELECT COUNT(*) FROM transactions WHERE user_id=?",(u["id"],)).fetchone()[0],
      "my_donations":conn.execute("SELECT COUNT(*) FROM books WHERE owner_id=?",(u["id"],)).fetchone()[0],
      "available":conn.execute("SELECT COUNT(*) FROM books WHERE status='Available'").fetchone()[0],
      "community":conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    }
    conn.close()
    return render_template("dashboard.html", user=u, transactions=mine, activity=recent, stats=stats)

@app.route("/books")
def books():
    q=request.args.get("q","").strip()
    category=request.args.get("category","")
    conn=db()
    sql="SELECT * FROM books WHERE 1=1"; params=[]
    if q:
        sql+=" AND (title LIKE ? OR author LIKE ? OR description LIKE ?)"
        params += [f"%{q}%"]*3
    if category:
        sql+=" AND category=?"; params.append(category)
    sql+=" ORDER BY CASE status WHEN 'Available' THEN 0 ELSE 1 END, title"
    rows=conn.execute(sql,params).fetchall()
    categories=[r["category"] for r in conn.execute("SELECT DISTINCT category FROM books ORDER BY category").fetchall()]
    conn.close()
    return render_template("books.html", books=rows, q=q, category=category, categories=categories)

@app.route("/book/<int:book_id>")
def book_detail(book_id):
    conn=db(); book=conn.execute("SELECT b.*,u.name owner_name FROM books b LEFT JOIN users u ON u.id=b.owner_id WHERE b.id=?",(book_id,)).fetchone()
    if not book: conn.close(); abort(404)
    history=conn.execute("""SELECT t.kind,t.status,t.created_at,u.name FROM transactions t JOIN users u ON u.id=t.user_id
                            WHERE t.book_id=? ORDER BY t.id DESC LIMIT 5""",(book_id,)).fetchall()
    conn.close()
    return render_template("book_detail.html", book=book, history=history)

@app.route("/donate", methods=["GET","POST"])
@login_required
def donate():
    if request.method=="POST":
        title=request.form.get("title","").strip(); author=request.form.get("author","").strip()
        category=request.form.get("category","Other"); condition=request.form.get("condition","Good")
        description=request.form.get("description","").strip(); location=request.form.get("location","Campus Library").strip()
        if not title or not author:
            flash("Book title and author are required.", "error")
        else:
            conn=db()
            conn.execute("""INSERT INTO books(title,author,category,description,condition,owner_id,source,status,location,created_at)
                            VALUES(?,?,?,?,?,?, 'Student Donation','Available',?,?)""",
                         (title,author,category,description,condition,current_user()["id"],location,datetime.now().isoformat(timespec="minutes")))
            conn.commit(); conn.close()
            log_activity(current_user()["id"], f"{current_user()['name']} donated “{title}”")
            flash("Thank you! Your book is now listed in the community catalogue.", "success")
            return redirect(url_for("books"))
    return render_template("donate.html")

@app.route("/request/<int:book_id>/<kind>", methods=["POST"])
@login_required
def request_book(book_id,kind):
    if kind not in ("Borrow","Exchange"): abort(404)
    conn=db(); book=conn.execute("SELECT * FROM books WHERE id=?",(book_id,)).fetchone()
    if not book: conn.close(); abort(404)
    if book["status"]!="Available":
        conn.close(); flash("This book is not currently available.", "error"); return redirect(url_for("book_detail",book_id=book_id))
    if book["owner_id"]==current_user()["id"]:
        conn.close(); flash("You cannot request your own donated book.", "error"); return redirect(url_for("book_detail",book_id=book_id))
    existing=conn.execute("SELECT id FROM transactions WHERE book_id=? AND user_id=? AND kind=? AND status='Pending'",(book_id,current_user()["id"],kind)).fetchone()
    if existing:
        conn.close(); flash("You already have a pending request for this book.", "info"); return redirect(url_for("dashboard"))
    conn.execute("INSERT INTO transactions(book_id,user_id,kind,status,created_at,note) VALUES(?,?,?,'Pending',?,'')",
                 (book_id,current_user()["id"],kind,datetime.now().isoformat(timespec="minutes")))
    conn.commit(); conn.close()
    log_activity(current_user()["id"], f"{current_user()['name']} requested to {kind.lower()} a book")
    flash(f"{kind} request sent to the librarian.", "success")
    return redirect(url_for("dashboard"))

@app.route("/my-books")
@login_required
def my_books():
    conn=db()
    donated=conn.execute("SELECT * FROM books WHERE owner_id=? ORDER BY id DESC",(current_user()["id"],)).fetchall()
    requests=conn.execute("""SELECT t.*,b.title,b.author,b.cover FROM transactions t JOIN books b ON b.id=t.book_id
                             WHERE t.user_id=? ORDER BY t.id DESC""",(current_user()["id"],)).fetchall()
    conn.close()
    return render_template("my_books.html", donated=donated, requests=requests)

@app.route("/admin")
@librarian_required
def admin():
    conn=db()
    pending=conn.execute("""SELECT t.*,b.title,b.author,u.name user_name,u.email FROM transactions t
                            JOIN books b ON b.id=t.book_id JOIN users u ON u.id=t.user_id
                            WHERE t.status='Pending' ORDER BY t.id""").fetchall()
    active=conn.execute("""SELECT t.*,b.title,b.author,u.name user_name,u.email FROM transactions t
                            JOIN books b ON b.id=t.book_id JOIN users u ON u.id=t.user_id
                            WHERE t.status='Approved' ORDER BY t.id""").fetchall()
    stats={
      "books":conn.execute("SELECT COUNT(*) FROM books").fetchone()[0],
      "users":conn.execute("SELECT COUNT(*) FROM users").fetchone()[0],
      "pending":len(pending),
      "completed":conn.execute("SELECT COUNT(*) FROM transactions WHERE status='Completed'").fetchone()[0]
    }
    conn.close()
    return render_template("admin.html", pending=pending, active=active, stats=stats)

@app.route("/admin/decision/<int:transaction_id>/<decision>", methods=["POST"])
@librarian_required
def decision(transaction_id,decision):
    if decision not in ("approve","reject","complete"): abort(404)
    conn=db()
    conn.execute("BEGIN IMMEDIATE")  # one decision at a time, so two approvals cannot both pass
    tr=conn.execute("SELECT * FROM transactions WHERE id=?",(transaction_id,)).fetchone()
    if not tr: conn.close(); abort(404)
    error=None
    if tr["status"]!=("Approved" if decision=="complete" else "Pending"):
        error="That request has already been handled."
    elif decision=="approve":
        taken=conn.execute("SELECT 1 FROM transactions WHERE book_id=? AND status='Approved'",(tr["book_id"],)).fetchone()
        status=conn.execute("SELECT status FROM books WHERE id=?",(tr["book_id"],)).fetchone()["status"]
        if taken or status!="Available":
            error="This book already has an approved request. Complete it first, or reject this one."
    if error:
        conn.close(); flash(error, "error"); return redirect(url_for("admin"))
    if decision=="approve":
        conn.execute("UPDATE transactions SET status='Approved' WHERE id=?",(transaction_id,))
        if tr["kind"]=="Borrow": conn.execute("UPDATE books SET status='Borrowed' WHERE id=?",(tr["book_id"],))
        msg="Request approved"
    elif decision=="complete":
        conn.execute("UPDATE transactions SET status='Completed' WHERE id=?",(transaction_id,))
        conn.execute("UPDATE books SET status='Available' WHERE id=?",(tr["book_id"],))
        msg="Book returned / exchange completed"
    else:
        conn.execute("UPDATE transactions SET status='Rejected' WHERE id=?",(transaction_id,))
        msg="Request rejected"
    conn.commit(); conn.close()
    log_activity(current_user()["id"],f"Librarian action: {msg.lower()}")
    flash(msg+".", "success")
    return redirect(url_for("admin"))

@app.route("/qr/<int:book_id>.png")
def qr_code(book_id):
    if qrcode is None:
        abort(503, "Install the qrcode[pil] package to enable QR codes.")
    conn=db(); book=conn.execute("SELECT id,title,author FROM books WHERE id=?",(book_id,)).fetchone(); conn.close()
    if not book: abort(404)
    payload=(app.config["BASE_URL"] or request.url_root).rstrip("/") + url_for("book_detail",book_id=book_id)
    img=qrcode.make(payload); buf=io.BytesIO(); img.save(buf,format="PNG"); buf.seek(0)
    return send_file(buf,mimetype="image/png",download_name=f"bookloop-book-{book_id}-qr.png")

@app.route("/librarian/labels")
@librarian_required
def labels():
    ids=[int(x) for x in request.args.get("ids","").split(",") if x.strip().isdecimal()][:200]
    sql="SELECT id,title FROM books"
    if ids: sql+=f" WHERE id IN ({','.join('?'*len(ids))})"
    conn=db(); rows=conn.execute(sql+" ORDER BY id LIMIT 200",ids).fetchall(); conn.close()
    return render_template("labels.html", books=rows)

@app.route("/librarian/scan")
@librarian_required
def scan():
    book_id=request.args.get("book_id",type=int)
    if book_id is not None:
        return redirect(url_for("book_detail",book_id=book_id))
    return render_template("scan.html")

@app.route("/map")
def nearby():
    conn=db()
    places=[dict(r) for r in conn.execute("""SELECT l.name,l.lat,l.lng,
              COUNT(b.id) available FROM locations l
              LEFT JOIN books b ON b.location=l.name AND b.status='Available'
              GROUP BY l.name ORDER BY l.name""")]
    unmapped=[r["location"] for r in conn.execute(
        "SELECT DISTINCT location FROM books WHERE location NOT IN (SELECT name FROM locations) ORDER BY location")]
    conn.close()
    return render_template("map.html", places=places, unmapped=unmapped)

@app.route("/map/location", methods=["POST"])
@librarian_required
def save_location():
    name=request.form.get("name","").strip()
    lat=request.form.get("lat",type=float); lng=request.form.get("lng",type=float)
    if not name or lat is None or lng is None or not (-90<=lat<=90 and -180<=lng<=180):
        flash("Enter a location name, a latitude (-90 to 90) and a longitude (-180 to 180).", "error")
    else:
        conn=db()
        conn.execute("""INSERT INTO locations(name,lat,lng) VALUES(?,?,?)
                        ON CONFLICT(name) DO UPDATE SET lat=excluded.lat, lng=excluded.lng""",(name,lat,lng))
        conn.commit(); conn.close()
        flash("Location saved.", "success")
    return redirect(url_for("nearby"))

@app.errorhandler(CSRFError)
def csrf_failed(e): return render_template("error.html", code=400, message="Your form expired. Go back, reload and try again."),400

@app.route("/recommendations")
@login_required
def recommendations():
    interest=request.args.get("interest","")
    conn=db(); rows=conn.execute("SELECT * FROM books WHERE status='Available'").fetchall(); conn.close()
    # Transparent, local content-based matching: no external AI API or paid key required.
    tokens=[x.lower() for x in interest.replace(","," ").split() if len(x)>2]
    scored=[]
    for b in rows:
        hay=(b["title"]+" "+b["author"]+" "+b["category"]+" "+b["description"]).lower()
        score=sum(2 if t in b["category"].lower() else 1 for t in tokens if t in hay)
        if not tokens: score=1
        scored.append((score,b))
    scored.sort(key=lambda x:(x[0],x[1]["title"]),reverse=True)
    return render_template("recommendations.html", books=[x[1] for x in scored[:6]], interest=interest, tokens=tokens)

@app.route("/api/stats")
def api_stats():
    conn=db()
    data={
      "labels":["Available","Borrowed"],
      "values":[conn.execute("SELECT COUNT(*) FROM books WHERE status='Available'").fetchone()[0],
                conn.execute("SELECT COUNT(*) FROM books WHERE status='Borrowed'").fetchone()[0]],
      "categories":[r["category"] for r in conn.execute("SELECT category FROM books GROUP BY category").fetchall()],
      "category_values":[r["n"] for r in conn.execute("SELECT COUNT(*) n FROM books GROUP BY category").fetchall()]
    }
    conn.close(); return jsonify(data)

@app.route("/impact")
def impact():
    conn=db()
    donated=conn.execute("SELECT COUNT(*) FROM books WHERE source='Student Donation'").fetchone()[0]
    available=conn.execute("SELECT COUNT(*) FROM books WHERE status='Available'").fetchone()[0]
    users=conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    circulation=conn.execute("SELECT COUNT(*) FROM transactions WHERE status IN ('Approved','Completed')").fetchone()[0]
    categories=conn.execute("SELECT category,COUNT(*) n FROM books GROUP BY category ORDER BY n DESC").fetchall()
    conn.close()
    return render_template("impact.html", donated=donated, available=available, users=users, circulation=circulation, categories=categories)

@app.errorhandler(404)
def not_found(e): return render_template("error.html", code=404, message="We couldn't find that page."),404

if __name__=="__main__":
    init_db()
    app.run(debug=os.environ.get("FLASK_DEBUG") == "1")
