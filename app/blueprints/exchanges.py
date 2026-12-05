from flask import Blueprint, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required
from .. import db
from ..models import CONDITIONS, Copy, ExchangeListing, ExchangeRequest
from ..services import exchange
from .common import attempt

bp = Blueprint("exchanges", __name__, url_prefix="/exchanges")


def field(name, limit=200):
    return request.form.get(name, "").strip()[:limit]


def back():
    return redirect(url_for("exchanges.mine"))


@bp.route("/")
@login_required
def browse():
    open_items = ExchangeListing.query.filter_by(status="open").order_by(ExchangeListing.id.desc()).all()
    return render_template(
        "exchanges.html", conditions=CONDITIONS,
        others=[x for x in open_items if x.owner_id != current_user.id],
        own=[x for x in open_items if x.owner_id == current_user.id])


@bp.post("/list")
@login_required
def create():
    fields = {k: field(k) for k in ("title", "author", "genre", "language", "condition")}
    if not all(fields.values()) or fields["condition"] not in CONDITIONS:
        flash("Please fill in all the book details.", "error")
    else:
        attempt(lambda: exchange.create_listing(
            current_user, fields, field("wishlist_genres"), field("wishlist_titles")),
            "Your book is listed for exchange.")
    return back()


@bp.post("/relist/<int:copy_id>")
@login_required
def relist(copy_id):
    copy = db.get_or_404(Copy, copy_id)
    attempt(lambda: exchange.relist(current_user, copy, field("wishlist_genres"),
                                    field("wishlist_titles")), "Listed.")
    return back()


@bp.post("/listings/<int:listing_id>/withdraw")
@login_required
def withdraw(listing_id):
    listing = db.get_or_404(ExchangeListing, listing_id)
    attempt(lambda: exchange.withdraw(current_user, listing), "Listing withdrawn.")
    return back()


@bp.post("/listings/<int:listing_id>/request")
@login_required
def send(listing_id):
    wanted = db.get_or_404(ExchangeListing, listing_id)
    offered = db.session.get(ExchangeListing, request.form.get("offered_id", 0, type=int))
    attempt(lambda: exchange.send_request(current_user, wanted, offered), "Request sent.")
    return back()


@bp.post("/requests/<int:request_id>/<any(accept, decline, cancel, confirm):action>")
@login_required
def act(request_id, action):
    req = db.get_or_404(ExchangeRequest, request_id)
    run = {"accept": lambda: exchange.respond(current_user, req, True, field("meet_note", 250)),
           "decline": lambda: exchange.respond(current_user, req, False),
           "cancel": lambda: exchange.cancel(current_user, req),
           "confirm": lambda: exchange.confirm(current_user, req)}[action]
    attempt(run, "Exchange updated.")
    return back()


@bp.route("/mine")
@login_required
def mine():
    listings = ExchangeListing.query.filter(ExchangeListing.owner_id == current_user.id,
                                            ExchangeListing.status != "closed").all()
    listed = {x.copy_id for x in listings}
    unlisted = [c for c in Copy.query.filter_by(owner_id=current_user.id) if c.id not in listed]
    everything = ExchangeRequest.query.order_by(ExchangeRequest.id.desc())
    sent = everything.filter(ExchangeRequest.requester_id == current_user.id).all()
    received = (everything.join(ExchangeListing, ExchangeRequest.listing_id == ExchangeListing.id)
                .filter(ExchangeListing.owner_id == current_user.id,
                        ExchangeRequest.requester_id != current_user.id).all())
    return render_template("my_exchanges.html", listings=listings, unlisted=unlisted,
                           sent=sent, received=received)
