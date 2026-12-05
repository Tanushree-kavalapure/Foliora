"""QR codes, printable labels and the librarian's scan desk."""
import io
import qrcode
from flask import (Blueprint, abort, current_app, redirect, render_template, request,
                   send_file, url_for)
from flask_login import current_user
from .. import db
from ..models import CONDITIONS, BorrowRecord, Copy, User
from ..services import library
from .common import attempt, require_own_institution, roles_required

bp = Blueprint("passport", __name__)
staff = roles_required("librarian", "admin")


@bp.route("/qr/<int:copy_id>.png")
def qr(copy_id):
    db.get_or_404(Copy, copy_id)
    base = current_app.config["BASE_URL"] or request.url_root
    image = qrcode.make(base.rstrip("/") + url_for("catalogue.passport", copy_id=copy_id))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    buffer.seek(0)
    return send_file(buffer, mimetype="image/png")


@bp.route("/librarian/labels")
@staff
def labels():
    query = Copy.query.filter(Copy.owner_id.is_(None), Copy.status != "removed")
    if current_user.role == "librarian":
        query = query.filter(Copy.institution_id == current_user.institution_id)
    ids = [int(x) for x in request.args.get("ids", "").split(",") if x.strip().isdigit()]
    if ids:
        query = query.filter(Copy.id.in_(ids))
    return render_template("labels.html", copies=query.order_by(Copy.id).limit(200).all())


@bp.route("/librarian/scan")
@staff
def scan():
    if copy_id := request.args.get("copy_id", type=int):
        return redirect(url_for("passport.desk", copy_id=copy_id))
    return render_template("scan.html")


def own_copy(copy_id):
    copy = db.get_or_404(Copy, copy_id)
    if copy.owner_id or copy.status == "removed":
        abort(404)
    require_own_institution(copy.institution_id)
    return copy


@bp.route("/librarian/copy/<int:copy_id>")
@staff
def desk(copy_id):
    copy = own_copy(copy_id)
    loan = BorrowRecord.query.filter_by(copy_id=copy.id, returned_on=None).first()
    return render_template("desk.html", copy=copy, loan=loan, conditions=CONDITIONS)


@bp.post("/librarian/copy/<int:copy_id>/<any(issue, update):action>")
@staff
def act(copy_id, action):
    copy = own_copy(copy_id)
    if action == "issue":
        user = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()

        def issue():
            if not user:
                raise library.RuleError("No account has that email.")
            library.borrow(user, copy)

        attempt(issue, "Issued.")
    else:
        condition = request.form.get("condition")
        if condition not in CONDITIONS:
            abort(400)
        copy.condition = condition
        library.log_event(copy, "Condition updated", current_user.id, condition)
        attempt(db.session.commit, "Updated.")
    return redirect(url_for("passport.desk", copy_id=copy.id))
