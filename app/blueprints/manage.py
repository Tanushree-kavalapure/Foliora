from datetime import date
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user
from .. import db
from ..models import CONDITIONS, Book, Copy, Institution
from ..services import inventory
from ..services.library import RuleError
from .common import attempt, require_own_institution, roles_required

bp = Blueprint("manage", __name__, url_prefix="/librarian")
staff = roles_required("librarian", "admin")


def allowed_institutions():
    if current_user.role == "admin":
        return Institution.query.all()
    return [current_user.institution]


def target_institution():
    inst = request.form.get("institution_id", 0, type=int)
    if not db.session.get(Institution, inst):
        abort(400)
    require_own_institution(inst)
    return inst


def back():
    return redirect(url_for("manage.inventory_page"))


@bp.route("/inventory")
@staff
def inventory_page():
    query = Copy.query.join(Book).filter(Copy.owner_id.is_(None), Copy.status != "removed")
    if current_user.role == "librarian":
        query = query.filter(Copy.institution_id == current_user.institution_id)
    if q := request.args.get("q", "").strip():
        query = query.filter(db.or_(Book.title.ilike(f"%{q}%"), Book.author.ilike(f"%{q}%"),
                                    Book.isbn.ilike(f"%{q}%")))
    return render_template("inventory.html", copies=query.order_by(Book.title, Copy.id).all(),
                           institutions=allowed_institutions(), conditions=CONDITIONS)


@bp.post("/inventory/add")
@staff
def add():
    inst = target_institution()

    def run():
        inventory.add_copies(request.form.to_dict(), inst, current_user.id)
        db.session.commit()

    attempt(run, "Added to inventory.")
    return back()


@bp.post("/inventory/import")
@staff
def import_file():
    inst = target_institution()
    file = request.files.get("file")
    if not file or not file.filename:
        flash("Choose a CSV file.", "error")
    else:
        try:
            total = inventory.import_csv(file.read(), inst, current_user.id)
            flash(f"Imported {total} copies.", "success")
        except RuleError as error:
            db.session.rollback()
            flash(str(error), "error")
    return back()


@bp.route("/inventory/<int:copy_id>", methods=["GET", "POST"])
@staff
def edit(copy_id):
    copy = db.get_or_404(Copy, copy_id)
    if copy.owner_id or copy.status == "removed":
        abort(404)
    require_own_institution(copy.institution_id)
    if request.method == "POST":
        values = {k: request.form.get(k, "").strip()
                  for k in ("title", "author", "genre", "language", "isbn", "description")}
        condition = request.form.get("condition")
        if not all(values[k] for k in ("title", "author", "genre", "language")) or condition not in CONDITIONS:
            flash("Title, author, genre, language and condition are required.", "error")
        else:
            for name, value in values.items():
                setattr(copy.book, name, value)  # title details are shared by all copies
            copy.condition = condition
            db.session.commit()
            flash("Saved.", "success")
            return back()
    return render_template("edit_copy.html", copy=copy, conditions=CONDITIONS)


@bp.post("/inventory/<int:copy_id>/remove")
@staff
def remove(copy_id):
    copy = db.get_or_404(Copy, copy_id)
    if copy.owner_id:
        abort(404)
    require_own_institution(copy.institution_id)
    attempt(lambda: inventory.remove_copy(copy, current_user.id), "Copy removed.")
    return back()


def parse_date(name):
    try:
        return date.fromisoformat(request.args.get(name, ""))
    except ValueError:
        return None


def filtered_log():
    return inventory.transactions(
        institution_id=current_user.institution_id if current_user.role == "librarian" else None,
        kind=request.args.get("type", ""), start=parse_date("from"), end=parse_date("to"),
        q=request.args.get("q", "").strip())


@bp.route("/transactions")
@staff
def log():
    return render_template("transactions.html", rows=filtered_log(),
                           types=("Donation", "Borrow", "Return", "Exchange"))


@bp.route("/transactions.csv")
@staff
def export():
    return Response(inventory.to_csv(filtered_log()), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=bookloop-transactions.csv"})
