"""Inventory, CSV import/export and the transaction log."""
import csv
import io
from .. import db
from ..models import (CONDITIONS, Book, BorrowRecord, Copy, Donation, ExchangeRequest,
                      Reservation)
from .library import RuleError, log_event, notify, release

MAX_ROWS = 500


def add_copies(row, institution_id, actor_id):
    """row: dict with title, author, genre and optional language, isbn, condition, copies, description."""
    data = {k: (v or "").strip() for k, v in row.items() if k}
    title, author, genre = data.get("title"), data.get("author"), data.get("genre")
    language = data.get("language") or "English"
    condition = data.get("condition") or "Good"
    count = data.get("copies") or "1"
    if not (title and author and genre):
        raise RuleError("title, author and genre are required.")
    if condition not in CONDITIONS:
        raise RuleError(f"condition must be one of: {', '.join(CONDITIONS)}.")
    if not (count.isdigit() and 1 <= int(count) <= 20):
        raise RuleError("copies must be a number from 1 to 20.")
    book = Book.query.filter(db.func.lower(Book.title) == title.lower(),
                             db.func.lower(Book.author) == author.lower(),
                             Book.language == language).first()
    if not book:
        book = Book(title=title, author=author, genre=genre, language=language,
                    isbn=data.get("isbn", ""), description=data.get("description", ""))
        db.session.add(book)
    for _ in range(int(count)):
        copy = Copy(book=book, institution_id=institution_id, condition=condition)
        db.session.add(copy)
        db.session.flush()
        log_event(copy, "Added to inventory", actor_id)
        release(copy)
    return int(count)


def import_csv(raw, institution_id, actor_id):
    """All rows are imported, or none."""
    try:
        reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        rows = list(reader)
    except (UnicodeDecodeError, csv.Error):
        raise RuleError("The file must be a UTF-8 CSV.")
    if not rows or not {"title", "author", "genre"} <= set(reader.fieldnames):
        raise RuleError("The CSV needs a header row with title, author and genre, plus data.")
    if len(rows) > MAX_ROWS:
        raise RuleError(f"Import at most {MAX_ROWS} rows at a time.")
    total = 0
    for number, row in enumerate(rows, start=2):
        try:
            total += add_copies(row, institution_id, actor_id)
        except RuleError as error:
            raise RuleError(f"Row {number}: {error} Nothing was imported.")
    db.session.commit()
    return total


def remove_copy(copy, actor_id):
    """Mark as removed so the passport history is kept."""
    if copy.status != "available":
        raise RuleError("Only an available copy can be removed.")
    copy.status = "removed"
    log_event(copy, "Removed from inventory", actor_id)
    db.session.flush()
    if not Copy.query.filter(Copy.book_id == copy.book_id, Copy.owner_id.is_(None),
                             Copy.status != "removed").first():
        for r in Reservation.query.filter_by(book_id=copy.book_id, status="waiting"):
            r.status = "cancelled"
            notify(r.user_id, f"'{copy.book.title}' is no longer held, so your reservation was cancelled.")
    db.session.commit()


def transactions(institution_id=None, kind="", start=None, end=None, q=""):
    """Newest first. A librarian (institution_id set) sees only their institution;
    member-to-member exchanges are visible to the admin only."""
    rows = []

    def add(when, type_, title, person, place, detail=""):
        rows.append({"date": when, "type": type_, "book": title, "person": person,
                     "institution": place, "detail": detail})

    donations = Donation.query
    loans = BorrowRecord.query.join(Copy)
    if institution_id:
        donations = donations.filter(Donation.institution_id == institution_id)
        loans = loans.filter(Copy.institution_id == institution_id)
    for d in donations:
        add(d.created_at.date(), "Donation", d.title, d.donor.name,
            d.institution.name if d.institution else "Any", d.status)
    for loan in loans:
        place = loan.copy.institution.name if loan.copy.institution else ""
        add(loan.borrowed_on, "Borrow", loan.copy.book.title, loan.user.name, place,
            f"Due {loan.due_on}")
        if loan.returned_on:
            add(loan.returned_on, "Return", loan.copy.book.title, loan.user.name, place)
    if not institution_id:
        for x in ExchangeRequest.query.filter_by(status="completed"):
            add(x.completed_on, "Exchange", x.listing.copy.book.title, x.requester.name, "",
                f"Swapped for {x.offered.copy.book.title}")
    q = q.lower()
    rows = [r for r in rows
            if (not kind or r["type"] == kind)
            and (not start or r["date"] >= start)
            and (not end or r["date"] <= end)
            and (not q or q in f"{r['book']} {r['person']}".lower())]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


def safe_cell(value):
    """Stop spreadsheet programs treating user text as a formula."""
    text = str(value)
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text


def to_csv(rows):
    out = io.StringIO()
    writer = csv.writer(out)
    columns = ["date", "type", "book", "person", "institution", "detail"]
    writer.writerow(columns)
    writer.writerows([safe_cell(r[c]) for c in columns] for r in rows)
    return out.getvalue()
