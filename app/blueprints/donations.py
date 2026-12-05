import os
import uuid
from datetime import date
from flask import (Blueprint, abort, current_app, flash, redirect, render_template, request,
                   send_from_directory, url_for)
from flask_login import current_user, login_required
from .. import db
from ..models import CONDITIONS, Donation, Institution
from ..models_phase3 import AIReport, Drive, DriveDonation
from ..services import ai, library
from .common import attempt, require_own_institution, roles_required

bp = Blueprint("donations", __name__)


def upload_dir():
    path = os.path.join(current_app.instance_path, "uploads")
    os.makedirs(path, exist_ok=True)
    return path


def read_image(file):
    """Return (bytes, extension) for a real JPEG/PNG of at most 2 MB, else None."""
    data = file.stream.read(2 * 1024 * 1024 + 1)
    if len(data) > 2 * 1024 * 1024:
        return None
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return data, ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return data, ".jpg"
    return None


def store(image):
    name = uuid.uuid4().hex + image[1]
    with open(os.path.join(upload_dir(), name), "wb") as target:
        target.write(image[0])
    return name


def open_drives():
    return Drive.query.filter(Drive.deadline >= date.today()).all()


@bp.route("/donate", methods=["GET", "POST"])
@login_required
def donate():
    if request.method == "POST":
        fields = {k: request.form.get(k, "").strip()
                  for k in ("title", "author", "isbn", "genre", "language", "condition")}
        required = ("title", "author", "genre", "language")
        if not all(fields[k] for k in required) or fields["condition"] not in CONDITIONS:
            flash("Please fill in all required fields.", "error")
        else:
            file = request.files.get("cover")
            cover = read_image(file) if file and file.filename else ""
            files = [f for f in request.files.getlist("photos") if f.filename]
            photos = [read_image(f) for f in files]
            if cover is None or None in photos:
                flash("Photos must be JPG or PNG, up to 2 MB each.", "error")
            elif photos and not 2 <= len(photos) <= 4:
                flash("Upload 2 to 4 condition photos, or none.", "error")
            else:
                drive = db.session.get(Drive, request.form.get("drive_id", 0, type=int))
                if drive and drive.deadline < date.today():
                    drive = None
                inst = drive.institution_id if drive else request.form.get("institution_id", type=int)
                if not (inst and db.session.get(Institution, inst)):
                    inst = None
                donation = Donation(donor_id=current_user.id, institution_id=inst,
                                    cover_file=store(cover) if cover else "", **fields)
                db.session.add(donation)
                db.session.flush()
                if drive:
                    db.session.add(DriveDonation(donation_id=donation.id, drive_id=drive.id))
                if photos:
                    result = ai.check_condition(current_user.id, [p[0] for p in photos])
                    report = AIReport(donation_id=donation.id,
                                      photos=",".join(store(p) for p in photos))
                    if result:
                        report.grade = result["grade"]
                        report.issues = ", ".join(result["issues"])[:500]
                        report.confidence = min(max(result["confidence"], 0), 1)
                    db.session.add(report)
                db.session.commit()
                flash("Donation submitted for verification.", "success")
                return redirect(url_for("donations.mine"))
    return render_template("donate.html", conditions=CONDITIONS, institutions=Institution.query.all(),
                           drives=open_drives(), ai_on=ai.enabled())


@bp.route("/donations/<int:donation_id>/photo/<int:number>")
@roles_required("librarian", "admin")
def photo(donation_id, number):
    donation = db.get_or_404(Donation, donation_id)
    if donation.institution_id:
        require_own_institution(donation.institution_id)
    report = AIReport.query.filter_by(donation_id=donation_id).first_or_404()
    names = report.photos.split(",")
    if number >= len(names):
        abort(404)
    return send_from_directory(upload_dir(), names[number])


@bp.route("/my-donations")
@login_required
def mine():
    items = Donation.query.filter_by(donor_id=current_user.id).order_by(Donation.id.desc()).all()
    return render_template("my_donations.html", items=items)


@bp.route("/donations/<int:donation_id>/cover")
@login_required
def cover(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    if current_user.role == "member" and donation.donor_id != current_user.id:
        abort(403)
    if not donation.cover_file:
        abort(404)
    return send_from_directory(upload_dir(), donation.cover_file)


@bp.route("/librarian/verify")
@roles_required("librarian", "admin")
def queue():
    query = Donation.query.filter(Donation.status.in_(["Submitted", "Under Verification"]))
    institutions = Institution.query.all()
    if current_user.role == "librarian":
        query = query.filter(db.or_(Donation.institution_id.is_(None),
                                    Donation.institution_id == current_user.institution_id))
        institutions = [current_user.institution]
    items = query.order_by(Donation.id).all()
    reports = {r.donation_id: r for r in AIReport.query.filter(
        AIReport.donation_id.in_([d.id for d in items]))}
    return render_template("verify.html", items=items, reports=reports, institutions=institutions)


@bp.post("/librarian/verify/<int:donation_id>")
@roles_required("librarian", "admin")
def decide(donation_id):
    donation = db.get_or_404(Donation, donation_id)
    if donation.institution_id:
        require_own_institution(donation.institution_id)
    target = donation.institution_id or request.form.get("institution_id", type=int)
    if not (target and db.session.get(Institution, target)):
        flash("Choose an institution.", "error")
    else:
        require_own_institution(target)
        attempt(lambda: library.decide_donation(
            donation, current_user, request.form.get("action"),
            request.form.get("notes", "").strip(), target), "Donation updated.")
    return redirect(url_for("donations.queue"))
