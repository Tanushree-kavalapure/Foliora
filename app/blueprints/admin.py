from flask import Blueprint, flash, redirect, render_template, request, url_for
from .. import db
from ..models import Institution, User
from ..models_phase3 import Location
from .common import roles_required

bp = Blueprint("admin", __name__, url_prefix="/admin")


@bp.route("/", methods=["GET", "POST"])
@roles_required("admin")
def manage():
    if request.method == "POST":
        if request.form.get("form") == "institution":
            name, city = request.form.get("name", "").strip(), request.form.get("city", "").strip()
            if name and city and not Institution.query.filter_by(name=name).first():
                place = Institution(name=name, city=city)
                db.session.add(place)
                db.session.flush()
                lat, lng = request.form.get("lat", type=float), request.form.get("lng", type=float)
                if lat is not None and lng is not None and -90 <= lat <= 90 and -180 <= lng <= 180:
                    db.session.add(Location(institution_id=place.id, lat=lat, lng=lng))
                db.session.commit()
                flash("Institution added.", "success")
            else:
                flash("Enter a new name and a city.", "error")
        else:
            user = User.query.filter_by(email=request.form.get("email", "").strip().lower()).first()
            inst = db.session.get(Institution, request.form.get("institution_id", 0, type=int))
            if user and inst and user.role != "admin":
                user.role, user.institution_id = "librarian", inst.id
                db.session.commit()
                flash(f"{user.name} is now a librarian.", "success")
            else:
                flash("Enter the email of a registered member and choose an institution.", "error")
        return redirect(url_for("admin.manage"))
    return render_template("admin.html", institutions=Institution.query.all(),
                           librarians=User.query.filter_by(role="librarian").all())


@bp.post("/librarians/<int:user_id>/remove")
@roles_required("admin")
def remove_librarian(user_id):
    user = db.get_or_404(User, user_id)
    if user.role == "librarian":
        user.role = "member"
        db.session.commit()
        flash("Librarian access removed.", "success")
    return redirect(url_for("admin.manage"))
