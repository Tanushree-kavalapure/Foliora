"""Reading clubs, donation drives and the analytics dashboard."""
import csv
import io
from collections import Counter
from datetime import date
from flask import Blueprint, Response, abort, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from .. import db
from ..models import Donation, Institution, User
from ..models_phase3 import (Club, ClubMember, ClubPost, Drive, DriveDonation,
                             DriveParticipant)
from ..services import analytics
from ..services.inventory import safe_cell
from ..services.library import notify
from .common import require_own_institution, roles_required
from .manage import parse_date

bp = Blueprint("community", __name__)
staff = roles_required("librarian", "admin")


def field(name, limit=200):
    return request.form.get(name, "").strip()[:limit]


def form_date(name):
    try:
        return date.fromisoformat(field(name))
    except ValueError:
        return None


def membership(model, **keys):
    return model.query.filter_by(**keys).first()


@bp.route("/clubs", methods=["GET", "POST"])
@login_required
def clubs():
    if request.method == "POST":
        name = field("name", 100)
        if not name or Club.query.filter(db.func.lower(Club.name) == name.lower()).first():
            flash("Choose a new club name.", "error")
        else:
            club = Club(name=name, topic=field("topic", 80), description=field("description", 500),
                        current_book=field("current_book"), meeting_on=form_date("meeting_on"),
                        owner_id=current_user.id, institution_id=current_user.institution_id)
            club.members.append(ClubMember(user_id=current_user.id))
            db.session.add(club)
            db.session.commit()
            return redirect(url_for("community.club", club_id=club.id))
    return render_template("clubs.html", clubs=Club.query.order_by(Club.name).all())


@bp.route("/clubs/<int:club_id>")
@login_required
def club(club_id):
    item = db.get_or_404(Club, club_id)
    return render_template("club.html", club=item,
                           joined=membership(ClubMember, club_id=club_id, user_id=current_user.id))


@bp.post("/clubs/<int:club_id>/<any(join, leave, post, update):action>")
@login_required
def club_action(club_id, action):
    item = db.get_or_404(Club, club_id)
    joined = membership(ClubMember, club_id=club_id, user_id=current_user.id)
    if action == "join" and not joined:
        db.session.add(ClubMember(club_id=club_id, user_id=current_user.id))
    elif action == "leave" and joined and item.owner_id != current_user.id:
        db.session.delete(joined)
    elif action == "post":
        if not joined:
            abort(403)
        if text := field("text", 500):
            db.session.add(ClubPost(club_id=club_id, user_id=current_user.id, text=text))
    elif action == "update":
        if item.owner_id != current_user.id:
            abort(403)
        item.current_book, item.meeting_on = field("current_book"), form_date("meeting_on")
    db.session.commit()
    return redirect(url_for("community.club", club_id=club_id))


def progress(drive):
    """Only approved donations count toward the goal."""
    donations = (Donation.query.join(DriveDonation, DriveDonation.donation_id == Donation.id)
                 .filter(DriveDonation.drive_id == drive.id, Donation.status == "Approved").all())
    return len(donations), Counter(d.donor.name for d in donations).most_common(5)


@bp.route("/drives")
@login_required
def drives():
    items = Drive.query.order_by(Drive.deadline.desc()).all()
    return render_template(
        "drives.html", drives=[(d, *progress(d)) for d in items], today=date.today(),
        going={p.drive_id for p in DriveParticipant.query.filter_by(user_id=current_user.id)})


@bp.post("/drives/<int:drive_id>/rsvp")
@login_required
def rsvp(drive_id):
    db.get_or_404(Drive, drive_id)
    existing = membership(DriveParticipant, drive_id=drive_id, user_id=current_user.id)
    if existing:
        db.session.delete(existing)
    else:
        db.session.add(DriveParticipant(drive_id=drive_id, user_id=current_user.id))
    db.session.commit()
    return redirect(url_for("community.drives"))


@bp.route("/librarian/drives/new", methods=["GET", "POST"])
@staff
def new_drive():
    places = Institution.query.all() if current_user.role == "admin" else [current_user.institution]
    if request.method == "POST":
        inst = db.session.get(Institution, request.form.get("institution_id", 0, type=int))
        goal = request.form.get("goal", 0, type=int)
        deadline = form_date("deadline")
        if not (inst and field("title") and field("place") and goal > 0 and deadline
                and deadline >= date.today()):
            flash("Fill in a title, place, positive goal and a future deadline.", "error")
        else:
            require_own_institution(inst.id)
            drive = Drive(title=field("title", 150), description=field("description", 500), goal=goal,
                          deadline=deadline, place=field("place", 150), institution_id=inst.id,
                          lat=request.form.get("lat", type=float), lng=request.form.get("lng", type=float))
            db.session.add(drive)
            for user in User.query.filter(db.func.lower(User.city) == inst.city.lower(),
                                          User.role == "member"):
                notify(user.id, f"New donation drive: {drive.title}"[:255])
            db.session.commit()
            return redirect(url_for("community.drives"))
    return render_template("new_drive.html", institutions=places)


def current_report():
    inst = (current_user.institution_id if current_user.role == "librarian"
            else request.args.get("institution", type=int))
    return analytics.report(inst, parse_date("from"), parse_date("to"))


@bp.route("/librarian/analytics")
@staff
def dashboard():
    return render_template("analytics.html", report=current_report(),
                           institutions=Institution.query.all())


@bp.route("/librarian/analytics.csv")
@staff
def export():
    data = current_report()
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["measure", "value"])
    writer.writerows(data["cards"].items())
    writer.writerow([])
    writer.writerow(["month", "donated", "borrowed"])
    writer.writerows(zip(data["months"], data["donated"], data["borrowed"]))
    writer.writerow([])
    writer.writerow(["institution", "borrows", "donations"])
    writer.writerows([safe_cell(n), b, d] for n, b, d in data["institutions"])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=bookloop-impact.csv"})
