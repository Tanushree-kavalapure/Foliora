import math
from flask import Blueprint, jsonify, render_template, request, session
from flask_login import current_user
from .. import db
from ..models import CONDITIONS, Book, Copy, ExchangeListing, Institution, User

from ..models_phase3 import AIReport, Location, Review, Wishlist
from ..services import smart

bp = Blueprint("catalogue", __name__)


def search():
    args = request.args
    query = Book.query.filter(Book.copies.any(Copy.status != "removed"))
    if q := args.get("q", "").strip():
        like = f"%{q}%"
        query = query.filter(db.or_(Book.title.ilike(like), Book.author.ilike(like),
                                    Book.description.ilike(like)))
    for name in ("genre", "language"):
        if args.get(name):
            query = query.filter(getattr(Book, name) == args[name])
    copy_filters = []
    if inst := args.get("institution", type=int):
        copy_filters.append(Copy.institution_id == inst)
    if args.get("condition"):
        copy_filters.append(Copy.condition == args["condition"])
    if args.get("available"):
        copy_filters.append(Copy.status == "available")
    if copy_filters:  # all filters must match the same copy
        query = query.filter(Book.copies.any(db.and_(*copy_filters)))
    books = query.order_by(Book.title).all()
    lat, lng, km = (args.get(k, type=float) for k in ("lat", "lng", "km"))
    if lat is not None and lng is not None and km:
        near = {p.institution_id for p in Location.query if distance(lat, lng, p.lat, p.lng) <= km}
        books = [b for b in books if any(c.institution_id in near for c in b.library_copies)]
    return books


def distance(lat1, lng1, lat2, lng2):
    """Great-circle distance in kilometres."""
    a, b, c, d = map(math.radians, (lat1, lng1, lat2, lng2))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def distinct(column):
    return [row[0] for row in db.session.query(column).distinct().order_by(column)]


@bp.route("/")
def home():
    stats = {"Titles": Book.query.count(), "Copies": Copy.query.filter(Copy.status != "removed").count(),
             "Readers": User.query.filter_by(role="member").count(),
             "Institutions": Institution.query.count()}
    featured = Book.query.order_by(Book.id.desc()).limit(4).all()
    picks = (smart.recommend(current_user, session.get("viewed", []))
             if current_user.is_authenticated else [])
    return render_template("home.html", stats=stats, featured=featured, picks=picks)


@bp.route("/about")
def about():
    return render_template("about.html")


@bp.route("/books")
def books():
    return render_template("books.html", books=search(), genres=distinct(Book.genre),
                           languages=distinct(Book.language), conditions=CONDITIONS,
                           institutions=Institution.query.all())


@bp.route("/api/books")
def api_books():
    return jsonify([{"id": b.id, "title": b.title, "author": b.author, "genre": b.genre,
                     "available": b.available_count} for b in search()])


@bp.route("/books/<int:book_id>")
def book_detail(book_id):
    book = db.get_or_404(Book, book_id)
    listings = (ExchangeListing.query.join(Copy)
                .filter(Copy.book_id == book.id, ExchangeListing.status == "open").all())
    from .discover import remember_genre
    remember_genre(book.genre)
    wished = current_user.is_authenticated and Wishlist.query.filter_by(
        user_id=current_user.id, book_id=book.id).first()
    return render_template("book_detail.html", book=book, listings=listings, wished=wished,
                           reviews=Review.query.filter_by(book_id=book.id).all())


@bp.route("/passport/<int:copy_id>")
def passport(copy_id):
    # Public page: shows events and places, never readers' names.
    copy = db.get_or_404(Copy, copy_id)
    report = AIReport.query.filter(AIReport.copy_id == copy.id, AIReport.grade != "").first()
    return render_template("passport.html", copy=copy, events=copy.events, report=report)
