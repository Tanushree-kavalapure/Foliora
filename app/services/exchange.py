"""Member-to-member exchange rules."""
from datetime import date
from .. import db
from ..models import Book, Copy, ExchangeListing, ExchangeRequest
from .library import RuleError, log_event, notify

ACTIVE = ("pending", "accepted")


def create_listing(user, fields, wishlist_genres, wishlist_titles):
    """List a new book the member owns."""
    book = Book.query.filter(db.func.lower(Book.title) == fields["title"].lower(),
                             db.func.lower(Book.author) == fields["author"].lower(),
                             Book.language == fields["language"]).first()
    if not book:
        book = Book(title=fields["title"], author=fields["author"], genre=fields["genre"],
                    language=fields["language"])
        db.session.add(book)
    copy = Copy(book=book, owner_id=user.id, condition=fields["condition"], status="personal")
    db.session.add(copy)
    db.session.flush()
    log_event(copy, "Listed for exchange", user.id)
    db.session.add(ExchangeListing(copy_id=copy.id, owner_id=user.id,
                                   wishlist_genres=wishlist_genres, wishlist_titles=wishlist_titles))
    db.session.commit()


def relist(user, copy, wishlist_genres, wishlist_titles):
    """List a book the member already owns, for example one received in a swap."""
    if copy.owner_id != user.id:
        raise RuleError("You do not own this book.")
    if ExchangeListing.query.filter(ExchangeListing.copy_id == copy.id,
                                    ExchangeListing.status != "closed").first():
        raise RuleError("This book is already listed.")
    db.session.add(ExchangeListing(copy_id=copy.id, owner_id=user.id,
                                   wishlist_genres=wishlist_genres, wishlist_titles=wishlist_titles))
    log_event(copy, "Listed for exchange", user.id)
    db.session.commit()


def requests_touching(*listing_ids):
    return ExchangeRequest.query.filter(
        ExchangeRequest.status.in_(ACTIVE),
        db.or_(ExchangeRequest.listing_id.in_(listing_ids),
               ExchangeRequest.offered_id.in_(listing_ids))).all()


def withdraw(user, listing):
    if listing.owner_id != user.id or listing.status != "open":
        raise RuleError("This listing cannot be withdrawn.")
    for req in requests_touching(listing.id):
        req.status = "declined"
        other = req.requester_id if req.requester_id != user.id else req.listing.owner_id
        notify(other, f"An exchange for '{listing.copy.book.title}' was withdrawn.")
    listing.status = "closed"
    db.session.commit()


def send_request(user, wanted, offered):
    if wanted.owner_id == user.id:
        raise RuleError("This is your own listing.")
    if not offered or offered.owner_id != user.id:
        raise RuleError("Offer one of your own listed books.")
    if wanted.status != "open" or offered.status != "open":
        raise RuleError("One of these books is no longer open for exchange.")
    if ExchangeRequest.query.filter_by(listing_id=wanted.id, requester_id=user.id,
                                       status="pending").first():
        raise RuleError("You have already asked for this book.")
    db.session.add(ExchangeRequest(listing_id=wanted.id, offered_id=offered.id, requester_id=user.id))
    notify(wanted.owner_id, f"{user.name} offers '{offered.copy.book.title}' "
                            f"for your '{wanted.copy.book.title}'.")
    db.session.commit()


def respond(user, req, accept, meet_note=""):
    if req.listing.owner_id != user.id or req.status != "pending":
        raise RuleError("You cannot answer this request.")
    title = req.listing.copy.book.title
    if not accept:
        req.status = "declined"
        notify(req.requester_id, f"Your exchange request for '{title}' was declined.")
    else:
        if req.listing.status != "open" or req.offered.status != "open":
            raise RuleError("One of these books is no longer open for exchange.")
        for other in requests_touching(req.listing_id, req.offered_id):
            if other.id != req.id:
                other.status = "declined"
                notify(other.requester_id, "An exchange request of yours was closed "
                                           "because the book is now taken.")
        req.status, req.meet_note = "accepted", meet_note
        req.listing.status = req.offered.status = "pending"
        notify(req.requester_id, f"Accepted: '{title}'. Arrange the hand-over, then confirm it.")
    db.session.commit()


def cancel(user, req):
    if user.id not in (req.requester_id, req.listing.owner_id) or req.status not in ACTIVE:
        raise RuleError("This request cannot be cancelled.")
    if req.status == "pending" and user.id != req.requester_id:
        raise RuleError("Use decline instead.")
    if req.status == "accepted":
        req.listing.status = req.offered.status = "open"
    req.status = "cancelled"
    other = req.listing.owner_id if user.id == req.requester_id else req.requester_id
    notify(other, f"The exchange for '{req.listing.copy.book.title}' was cancelled.")
    db.session.commit()


def confirm(user, req):
    """Both sides confirm the hand-over; ownership then swaps."""
    owner_id = req.listing.owner_id
    if req.status != "accepted" or user.id not in (owner_id, req.requester_id):
        raise RuleError("There is nothing to confirm.")
    if user.id == owner_id:
        req.owner_confirmed = True
    else:
        req.requester_confirmed = True
    if req.owner_confirmed and req.requester_confirmed:
        wanted, offered = req.listing.copy, req.offered.copy
        wanted.owner_id, offered.owner_id = req.requester_id, owner_id
        log_event(wanted, "Exchanged", user.id)
        log_event(offered, "Exchanged", user.id)
        req.status, req.completed_on = "completed", date.today()
        req.listing.status = req.offered.status = "closed"
        for uid in (owner_id, req.requester_id):
            notify(uid, "Your exchange is complete.")
    db.session.commit()
