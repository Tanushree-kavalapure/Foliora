from urllib.parse import urlsplit
from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required, login_user, logout_user
from .. import db
from ..models import Institution, Notification, User

bp = Blueprint("auth", __name__)


def safe_next(target):
    """Only follow redirects that stay on this site."""
    parts = urlsplit((target or "").replace("\\", "/"))
    ok = target and not parts.scheme and not parts.netloc and parts.path.startswith("/")
    return target if ok else url_for("circulation.dashboard")


def read_profile(user):
    """Copy name, city and institution from the form. Returns False if invalid."""
    user.name = request.form.get("name", "").strip()
    user.city = request.form.get("city", "").strip()
    chosen = request.form.get("institution_id", type=int)
    # Staff cannot move themselves to another institution.
    if user.role in (None, "member"):
        user.institution_id = chosen if chosen and db.session.get(Institution, chosen) else None
    return bool(user.name and user.city)


@bp.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        # Public sign-up always creates a member; the admin assigns staff roles.
        user = User(role="member", email=request.form.get("email", "").strip().lower())
        password = request.form.get("password", "")
        if not read_profile(user) or "@" not in user.email or len(password) < 8:
            flash("Fill in name, city, a valid email and a password of 8+ characters.", "error")
        elif User.query.filter_by(email=user.email).first():
            flash("That email is already registered.", "error")
        else:
            user.set_password(password)
            db.session.add(user)
            db.session.commit()
            login_user(user)
            flash("Welcome to Foliora!", "success")
            return redirect(url_for("discover.preferences"))
    return render_template("register.html", institutions=Institution.query.all())


@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
        if user and user.check_password(request.form.get("password", "")):
            login_user(user)
            return redirect(safe_next(request.args.get("next")))
        flash("Email or password is incorrect.", "error")
    return render_template("login.html")


@bp.post("/logout")
@login_required
def logout():
    logout_user()
    flash("Signed out.", "success")
    return redirect(url_for("catalogue.home"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        if read_profile(current_user):
            db.session.commit()
            flash("Profile saved.", "success")
            return redirect(url_for("auth.profile"))
        db.session.rollback()
        flash("Name and city are required.", "error")
    return render_template("profile.html", institutions=Institution.query.all())


@bp.route("/notifications")
@login_required
def notifications():
    items = (Notification.query.filter_by(user_id=current_user.id)
             .order_by(Notification.id.desc()).limit(50).all())
    fresh = {n.id for n in items if not n.read}
    page = render_template("notifications.html", items=items, fresh=fresh, unread=0)
    Notification.query.filter(Notification.id.in_(fresh)).update({"read": True})
    db.session.commit()
    return page
