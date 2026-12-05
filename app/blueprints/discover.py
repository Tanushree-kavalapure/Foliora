"""AI discovery, recommendations preferences, wishlist, reviews, matching, covers and map."""
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   send_from_directory, session, url_for)
from flask_login import current_user, login_required
from .. import db
from ..models import Book, Donation, Institution
from ..models_phase3 import Location, Preference, Review, Wishlist
from ..services import ai, smart
from .donations import read_image, upload_dir

bp = Blueprint("discover", __name__)


@bp.route("/discover", methods=["GET", "POST"])
def find():
    query = request.values.get("q", "").strip()[:300]
    books = smart.visible_books()
    results, source, cover = [], "", None
    uploaded = request.files.get("cover")
    if request.method == "POST" and uploaded and uploaded.filename:
        if not current_user.is_authenticated:
            abort(403)
        data = read_image(uploaded)
        if not data:
            flash("Upload a JPG or PNG under 2 MB.", "error")
        else:
            cover = ai.read_cover(current_user.id, data[0])
            if not cover or not cover["title"]:
                flash("Could not read the cover. Image search needs the AI service; "
                      "try typing the title instead.", "error")
            else:
                query = f"{cover['title']} {cover['author']}".strip()
                results = smart.tfidf_search(query, books)
                source = "cover"
    elif query:
        picks = ai.rank_books(current_user.id, query, books) if current_user.is_authenticated else None
        if picks is not None:
            by_id = {b.id: b for b in books}
            results = [(by_id[p["id"]], p["reason"]) for p in picks if p["id"] in by_id]
            source = "AI"
        else:
            results, source = smart.tfidf_search(query, books), "keyword"
    return render_template("discover.html", q=query, results=results, source=source,
                           cover=cover, ai_on=ai.enabled())


@bp.route("/preferences", methods=["GET", "POST"])
@login_required
def preferences():
    item = db.session.get(Preference, current_user.id) or Preference(user_id=current_user.id)
    genres = [row[0] for row in db.session.query(Book.genre).distinct().order_by(Book.genre)]
    if request.method == "POST":
        item.genres = ",".join(request.form.getlist("genres"))[:300]
        item.language = request.form.get("language", "").strip()[:40]
        item.interests = request.form.get("interests", "").strip()[:300]
        db.session.add(item)
        db.session.commit()
        flash("Preferences saved.", "success")
        return redirect(url_for("circulation.dashboard"))
    return render_template("preferences.html", item=item, genres=genres,
                           chosen=(item.genres or "").split(","))


@bp.route("/wishlist")
@login_required
def wishlist():
    return render_template("wishlist.html", items=Wishlist.query.filter_by(user_id=current_user.id).all())


@bp.post("/books/<int:book_id>/wishlist")
@login_required
def toggle_wishlist(book_id):
    db.get_or_404(Book, book_id)
    item = Wishlist.query.filter_by(user_id=current_user.id, book_id=book_id).first()
    if item:
        db.session.delete(item)
        flash("Removed from your wishlist.", "success")
    else:
        db.session.add(Wishlist(user_id=current_user.id, book_id=book_id))
        flash("Added to your wishlist.", "success")
    db.session.commit()
    return redirect(url_for("catalogue.book_detail", book_id=book_id))


@bp.post("/books/<int:book_id>/review")
@login_required
def review(book_id):
    db.get_or_404(Book, book_id)
    rating = request.form.get("rating", 0, type=int)
    if rating not in range(1, 6):
        abort(400)
    item = (Review.query.filter_by(user_id=current_user.id, book_id=book_id).first()
            or Review(user_id=current_user.id, book_id=book_id))
    item.rating, item.text = rating, request.form.get("text", "").strip()[:500]
    db.session.add(item)
    db.session.commit()
    flash("Review saved.", "success")
    return redirect(url_for("catalogue.book_detail", book_id=book_id))


@bp.route("/books/<int:book_id>/cover")
def book_cover(book_id):
    """Public cover: the photo from an approved donation of this title."""
    book = db.get_or_404(Book, book_id)
    donation = Donation.query.filter(Donation.status == "Approved", Donation.cover_file != "",
                                     db.func.lower(Donation.title) == book.title.lower(),
                                     db.func.lower(Donation.author) == book.author.lower()).first()
    if not donation:
        abort(404)
    return send_from_directory(upload_dir(), donation.cover_file)


@bp.route("/matches")
@login_required
def matches():
    return render_template("matches.html", matches=smart.matches_for(current_user),
                           loops=smart.loops_for(current_user))


@bp.route("/map")
def nearby():
    places = []
    for item in Location.query.all():
        count = sum(1 for c in db.session.query(Book).all() for x in c.library_copies
                    if x.institution_id == item.institution_id and x.status == "available")
        places.append({"name": item.institution.name, "city": item.institution.city,
                       "lat": item.lat, "lng": item.lng, "available": count})
    return render_template("map.html", places=places,
                           missing=Institution.query.count() - len(places))


def remember_genre(genre):
    seen = [g for g in session.get("viewed", []) if g != genre]
    session["viewed"] = (seen + [genre])[-5:]
