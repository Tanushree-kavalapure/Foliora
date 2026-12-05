from flask import Blueprint, abort, redirect, render_template, request, url_for, session
from flask_login import current_user, login_required
from .. import db
from ..models import CONDITIONS, Book, BorrowRecord, Copy, Reservation
from ..services import analytics, library, smart
from .common import attempt, require_own_institution, roles_required

bp = Blueprint("circulation", __name__, cli_group=None)


@bp.route("/dashboard")
@login_required
def dashboard():
    loans = library.active_loans(current_user.id)
    history = (BorrowRecord.query.filter(BorrowRecord.user_id == current_user.id,
                                         BorrowRecord.returned_on.isnot(None))
               .order_by(BorrowRecord.id.desc()).limit(10).all())
    holds = Reservation.query.filter(Reservation.user_id == current_user.id,
                                     Reservation.status.in_(["waiting", "ready"])).all()
    return render_template("dashboard.html", loans=loans, history=history, holds=holds,
                           picks=smart.recommend(current_user, session.get("viewed", [])),
                           impact=analytics.mine(current_user.id))


@bp.post("/borrow/<int:copy_id>")
@login_required
def borrow(copy_id):
    copy = db.get_or_404(Copy, copy_id)
    attempt(lambda: library.borrow(current_user, copy), "Borrowed. Collect it from the library.")
    return redirect(url_for("catalogue.book_detail", book_id=copy.book_id))


@bp.post("/reserve/<int:book_id>")
@login_required
def reserve(book_id):
    book = db.get_or_404(Book, book_id)
    attempt(lambda: library.reserve(current_user, book), "You are in the queue.")
    return redirect(url_for("catalogue.book_detail", book_id=book_id))


@bp.post("/reservations/<int:reservation_id>/cancel")
@login_required
def cancel(reservation_id):
    reservation = db.get_or_404(Reservation, reservation_id)
    if reservation.user_id != current_user.id:
        abort(403)
    attempt(lambda: library.cancel_reservation(reservation), "Reservation cancelled.")
    return redirect(url_for("circulation.dashboard"))


@bp.post("/loans/<int:loan_id>/extend")
@login_required
def extend(loan_id):
    loan = db.get_or_404(BorrowRecord, loan_id)
    if loan.user_id != current_user.id:
        abort(403)
    attempt(lambda: library.extend(loan), "Loan extended.")
    return redirect(url_for("circulation.dashboard"))


@bp.route("/librarian/loans")
@roles_required("librarian", "admin")
def loans():
    query = BorrowRecord.query.join(Copy).filter(BorrowRecord.returned_on.is_(None))
    if current_user.role == "librarian":
        query = query.filter(Copy.institution_id == current_user.institution_id)
    items = query.order_by(BorrowRecord.due_on).all()
    if request.args.get("overdue"):
        items = [i for i in items if i.overdue]
    return render_template("loans.html", items=items, conditions=CONDITIONS)


@bp.post("/librarian/loans/<int:loan_id>/return")
@roles_required("librarian", "admin")
def return_loan(loan_id):
    loan = db.get_or_404(BorrowRecord, loan_id)
    require_own_institution(loan.copy.institution_id)
    condition = request.form.get("condition")
    if condition not in CONDITIONS:
        abort(400)
    attempt(lambda: library.return_copy(loan, current_user, condition), "Return recorded.")
    return redirect(url_for("circulation.loans"))


@bp.cli.command("reminders")
def reminders():
    """Daily due-date and overdue check."""
    print(f"{library.send_due_reminders()} reminder(s) sent.")
