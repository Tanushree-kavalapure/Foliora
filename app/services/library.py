"""Circulation rules. Routes call these; each raises RuleError with a user-facing message."""
from datetime import date, timedelta
from flask import current_app
from .. import db
from ..models import (Book, BorrowRecord, Copy, Donation, Notification,
                      PassportEvent, Reservation)
from ..models_phase3 import AIReport


class RuleError(Exception):
    pass


def notify(user_id, message):
    db.session.add(Notification(user_id=user_id, message=message))


def log_event(copy, event_type, actor_id, notes=""):
    db.session.add(PassportEvent(copy_id=copy.id, event_type=event_type,
                                 actor_id=actor_id, notes=notes))


def active_loans(user_id):
    return BorrowRecord.query.filter_by(user_id=user_id, returned_on=None).all()


def borrow(user, copy):
    hold = Reservation.query.filter_by(user_id=user.id, copy_id=copy.id, status="ready").first()
    if copy.owner_id:
        raise RuleError("That is a member's own book; request an exchange instead.")
    if copy.status != "available" and not (copy.status == "on_hold" and hold):
        raise RuleError("That copy is not available.")
    loans = active_loans(user.id)
    if len(loans) >= current_app.config["BORROW_LIMIT"]:
        raise RuleError("You have reached your borrowing limit.")
    if any(loan.copy.book_id == copy.book_id for loan in loans):
        raise RuleError("You already have a copy of this book.")
    # Conditional update so two people cannot take the same copy at once.
    taken = Copy.query.filter_by(id=copy.id, status=copy.status).update({"status": "borrowed"})
    if not taken:
        raise RuleError("Someone else just took that copy.")
    record = BorrowRecord(copy_id=copy.id, user_id=user.id,
                          due_on=date.today() + timedelta(days=current_app.config["LOAN_DAYS"]))
    db.session.add(record)
    open_holds = Reservation.query.filter(
        Reservation.user_id == user.id, Reservation.book_id == copy.book_id,
        Reservation.status.in_(["waiting", "ready"])).all()
    for r in open_holds:
        other = r.copy if r.copy_id and r.copy_id != copy.id else None
        r.status = "done"
        if other:
            release(other)
    log_event(copy, "Borrowed", user.id, f"Due {record.due_on:%d %b %Y}")
    db.session.commit()
    return record


def release(copy):
    """Hold a freed copy for the next person in the queue, otherwise make it available."""
    nxt = (Reservation.query.filter_by(book_id=copy.book_id, status="waiting")
           .order_by(Reservation.id).first())
    if nxt:
        copy.status = "on_hold"
        nxt.status, nxt.copy_id = "ready", copy.id
        notify(nxt.user_id, f"'{copy.book.title}' is ready for you at {copy.institution.name}.")
    else:
        copy.status = "available"


def return_copy(record, librarian, condition):
    if record.returned_on:
        raise RuleError("This loan is already closed.")
    record.returned_on = date.today()
    record.copy.condition = condition
    log_event(record.copy, "Returned", librarian.id, f"Condition: {condition}")
    release(record.copy)
    db.session.commit()


def extend(record):
    if record.returned_on or record.extended or record.overdue:
        raise RuleError("This loan cannot be extended.")
    if Reservation.query.filter_by(book_id=record.copy.book_id, status="waiting").first():
        raise RuleError("Another reader is waiting for this book.")
    record.due_on += timedelta(days=current_app.config["LOAN_DAYS"])
    record.extended = True
    db.session.commit()


def reserve(user, book):
    if book.available_count:
        raise RuleError("A copy is available now, so you can borrow it directly.")
    if not book.library_copies:
        raise RuleError("This book has no copies yet.")
    if any(loan.copy.book_id == book.id for loan in active_loans(user.id)):
        raise RuleError("You already have this book.")
    if Reservation.query.filter(Reservation.user_id == user.id, Reservation.book_id == book.id,
                                Reservation.status.in_(["waiting", "ready"])).first():
        raise RuleError("You are already in the queue.")
    db.session.add(Reservation(book_id=book.id, user_id=user.id))
    db.session.commit()


def cancel_reservation(reservation):
    if reservation.status not in ("waiting", "ready"):
        raise RuleError("This reservation is already closed.")
    held = reservation.copy if reservation.status == "ready" else None
    reservation.status = "cancelled"
    if held:
        release(held)
    db.session.commit()


def decide_donation(donation, librarian, action, notes, institution_id):
    if donation.status not in ("Submitted", "Under Verification"):
        raise RuleError("This donation has already been decided.")
    if action == "review":
        donation.status = "Under Verification"
    elif action == "reject":
        if not notes:
            raise RuleError("Give a reason for rejecting.")
        donation.status = "Rejected"
    elif action == "approve":
        book = Book.query.filter(db.func.lower(Book.title) == donation.title.lower(),
                                 db.func.lower(Book.author) == donation.author.lower(),
                                 Book.language == donation.language).first()
        if not book:
            book = Book(title=donation.title, author=donation.author, isbn=donation.isbn,
                        genre=donation.genre, language=donation.language)
            db.session.add(book)
        copy = Copy(book=book, institution_id=institution_id, condition=donation.condition)
        db.session.add(copy)
        db.session.flush()
        log_event(copy, "Donated", donation.donor_id)
        log_event(copy, "Verified", librarian.id, notes)
        report = AIReport.query.filter_by(donation_id=donation.id).first()
        if report:
            report.copy_id = copy.id
        release(copy)  # serves any waiting reservation
        donation.status, donation.institution_id = "Approved", institution_id
    else:
        raise RuleError("Unknown action.")
    donation.notes = notes
    notify(donation.donor_id, f"Your donation '{donation.title}' is now: {donation.status}.")
    db.session.commit()


def send_due_reminders():
    """Daily check. Returns the number of reminders sent."""
    soon = date.today() + timedelta(days=2)
    loans = BorrowRecord.query.filter(BorrowRecord.returned_on.is_(None),
                                      BorrowRecord.due_on <= soon).all()
    for loan in loans:
        state = "is overdue" if loan.overdue else f"is due on {loan.due_on:%d %b}"
        notify(loan.user_id, f"'{loan.copy.book.title}' {state}.")
    db.session.commit()
    return len(loans)
