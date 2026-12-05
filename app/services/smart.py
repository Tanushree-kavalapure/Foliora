"""Local, explainable search, recommendation and exchange matching."""
import math
import re
from collections import Counter
from ..models import Book, BorrowRecord, Copy, ExchangeListing
from ..models_phase3 import Preference, Review, Wishlist

STOP = set("a an and are at book books by easy find for from good grade i in is it me my of on or "
           "read some story student that the to want with about learn".split())


def tokens(text):
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    return [w[:-1] if len(w) > 4 and w.endswith("s") else w for w in words if w not in STOP]


def visible_books():
    return Book.query.filter(Book.copies.any(Copy.status != "removed")).all()


def tfidf_search(query, books, limit=8):
    docs = [Counter(tokens(f"{b.title} {b.title} {b.author} {b.genre} {b.description}")) for b in books]
    frequency = Counter(word for doc in docs for word in doc)

    def vector(counts):
        return {w: n * (math.log((1 + len(docs)) / (1 + frequency[w])) + 1) for w, n in counts.items()}

    def norm(v):
        return math.sqrt(sum(x * x for x in v.values())) or 1

    wanted = vector(Counter(tokens(query)))
    results = []
    for book, doc in zip(books, docs):
        found = vector(doc)
        shared = set(wanted) & set(found)
        if shared:
            score = sum(wanted[w] * found[w] for w in shared) / (norm(wanted) * norm(found))
            results.append((score, book, "Matches: " + ", ".join(sorted(shared))))
    results.sort(key=lambda r: (-r[0], r[1].title))
    return [(book, reason) for _, book, reason in results[:limit]]


def split_list(text):
    return {part.strip().lower() for part in (text or "").split(",") if part.strip()}


def recommend(user, viewed_genres=(), limit=4):
    """Content signals (history, ratings, wishlist, preferences) plus co-borrowing."""
    loans = BorrowRecord.query.all()
    read_by = {}
    for loan in loans:
        read_by.setdefault(loan.user_id, set()).add(loan.copy.book_id)
    mine = read_by.get(user.id, set())
    rated = {r.book_id: r.rating for r in Review.query.filter_by(user_id=user.id)}
    preference = Preference.query.get(user.id)
    wished = [w.book for w in Wishlist.query.filter_by(user_id=user.id)]
    liked = [b for b in Book.query.filter(Book.id.in_(mine | {i for i, r in rated.items() if r >= 4}))
             if rated.get(b.id, 4) >= 3]
    scored = []
    for book in visible_books():
        if book.id in mine or book.id in rated:
            continue
        score, reasons = 0.0, []

        def add(points, reason):
            nonlocal score
            score += points
            reasons.append((points, reason))

        for other in liked:
            if other.author == book.author:
                add(3, f"Because you read {other.title}")
                break
        for other in liked:
            if other.genre == book.genre:
                add(2, f"Because you read {other.title}")
                break
        overlap = [(len(ids & mine), ids) for uid, ids in read_by.items() if uid != user.id and book.id in ids]
        together = sum(n for n, _ in overlap)
        if together:
            add(min(together, 4), "Readers with similar history borrowed this")
        if any(w.genre == book.genre for w in wished):
            add(1.5, "Similar to your wishlist")
        if preference:
            if book.genre.lower() in split_list(preference.genres):
                add(1.5, f"You like {book.genre}")
            if preference.language and preference.language.lower() == book.language.lower():
                add(0.2, f"In {book.language}")
            if set(tokens(preference.interests)) & set(tokens(f"{book.title} {book.description}")):
                add(1, "Matches your interests")
        if book.genre in viewed_genres:
            add(0.5, f"You have been browsing {book.genre}")
        reason = max(reasons)[1] if reasons else "Available to explore"
        scored.append((score, book.available_count > 0, book, reason))
    scored.sort(key=lambda s: (-s[0], not s[1], s[2].title))
    return [(book, reason) for _, _, book, reason in scored[:limit]]


RANK = {"Poor": 0, "Fair": 1, "Good": 2, "Like New": 3}


def wants(listing, other):
    """Does listing's owner want other's book? An empty wishlist matches nothing specific."""
    book = other.copy.book
    return (book.genre.lower() in split_list(listing.wishlist_genres)
            or any(t in book.title.lower() or t in book.author.lower()
                   for t in split_list(listing.wishlist_titles)))


def match_score(mine, theirs):
    score, why = 0, []
    if wants(theirs, mine):
        score += 35
        why.append(f"they want {mine.copy.book.genre}")
    if wants(mine, theirs):
        score += 35
        why.append(f"you want {theirs.copy.book.genre}")
    a, b = mine.owner, theirs.owner
    if a.institution_id and a.institution_id == b.institution_id:
        score += 20
        why.append("same institution")
    elif a.city.strip().lower() == b.city.strip().lower():
        score += 15
        why.append(f"both in {a.city}")
    score += 10 - 3 * abs(RANK[mine.copy.condition] - RANK[theirs.copy.condition])
    return max(score, 0), ", ".join(why) or "similar condition"


def matches_for(user, limit=10):
    listings = ExchangeListing.query.filter_by(status="open").all()
    mine = [x for x in listings if x.owner_id == user.id]
    results = []
    for theirs in listings:
        if theirs.owner_id == user.id:
            continue
        options = [(*match_score(m, theirs), m) for m in mine if wants(m, theirs) or wants(theirs, m)]
        if options:
            score, why, offer = max(options, key=lambda o: o[0])
            results.append({"percent": score, "why": why, "offer": offer, "listing": theirs})
    return sorted(results, key=lambda r: -r["percent"])[:limit]


def loops_for(user, limit=5):
    """Three-way loops: you give to B, B gives to C, C gives to you."""
    listings = ExchangeListing.query.filter_by(status="open").all()
    found = []
    for a in (x for x in listings if x.owner_id == user.id):
        for b in (x for x in listings if x.owner_id != user.id and wants(x, a)):
            for c in listings:
                if c.owner_id not in (user.id, b.owner_id) and wants(c, b) and wants(a, c):
                    found.append((a, b, c))
                    if len(found) == limit:
                        return found
    return found
