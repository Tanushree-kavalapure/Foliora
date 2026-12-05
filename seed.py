"""Load demo data: 3 institutions, 30 books, 4 users per role.

Set SEED_PASSWORD (8+ characters) in .env or the environment. Without it, a random
password is generated and printed once.
"""
import os
import secrets
import sys
from app import create_app, db
from app.models import Book, Copy, Institution, PassportEvent, User

BOOKS = {
    "Technology": ["Clean Code|Robert C. Martin", "Python Crash Course|Eric Matthes",
                   "Introduction to Algorithms|Cormen et al.", "The Pragmatic Programmer|Hunt and Thomas",
                   "Head First Java|Sierra and Bates", "Computer Networks|Andrew S. Tanenbaum"],
    "Fiction": ["The Alchemist|Paulo Coelho", "Malgudi Days|R. K. Narayan", "The Guide|R. K. Narayan",
                "To Kill a Mockingbird|Harper Lee", "Animal Farm|George Orwell",
                "The Little Prince|Antoine de Saint-Exupery"],
    "Biography": ["Wings of Fire|A. P. J. Abdul Kalam", "The Story of My Experiments with Truth|M. K. Gandhi",
                  "Steve Jobs|Walter Isaacson", "I Am Malala|Malala Yousafzai",
                  "Playing It My Way|Sachin Tendulkar", "The Diary of a Young Girl|Anne Frank"],
    "Science": ["A Brief History of Time|Stephen Hawking", "Cosmos|Carl Sagan",
                "The Selfish Gene|Richard Dawkins", "Silent Spring|Rachel Carson",
                "The Gene|Siddhartha Mukherjee", "Six Easy Pieces|Richard Feynman"],
    "Personal Growth": ["Atomic Habits|James Clear", "Ikigai|Garcia and Miralles", "Deep Work|Cal Newport",
                        "Mindset|Carol Dweck", "The 7 Habits of Highly Effective People|Stephen Covey",
                        "The Psychology of Money|Morgan Housel"],
}

app = create_app()  # loading the config also reads .env
password = os.environ.get("SEED_PASSWORD", "")
generated = not password
if generated:
    password = secrets.token_urlsafe(12)
elif len(password) < 8:
    sys.exit("SEED_PASSWORD must be at least 8 characters.")

with app.app_context():
    if User.query.first() and "--reset" not in sys.argv:
        sys.exit("The database already has data. Run 'python seed.py --reset' to erase and reseed it.")
    db.drop_all()
    db.create_all()
    places = [Institution(name=n, city=c) for n, c in (
        ("SGBIT Library", "Belagavi"), ("City Public School", "Belagavi"), ("Community Shelf", "Hubballi"))]
    db.session.add_all(places)
    db.session.flush()
    for role in ("member", "librarian", "admin"):
        for n in range(1, 5):
            place = places[(n - 1) % 3]
            user = User(name=f"Demo {role.title()} {n}", email=f"{role}{n}@bookloop.demo",
                        role=role, city=place.city, institution_id=place.id)
            user.set_password(password)
            db.session.add(user)
    index = 0
    for genre, entries in BOOKS.items():
        for entry in entries:
            title, author = entry.split("|")
            book = Book(title=title, author=author, genre=genre, language="English",
                        description=f"A {genre.lower()} book by {author}.")
            for k in range(1 + index % 2):
                book.copies.append(Copy(institution_id=places[(index + k) % 3].id, condition="Good"))
            db.session.add(book)
            index += 1
    db.session.flush()
    db.session.add_all([PassportEvent(copy_id=c.id, event_type="Added to inventory") for c in Copy.query])
    db.session.commit()
    print(f"Seeded {Institution.query.count()} institutions, {Book.query.count()} books, "
          f"{User.query.count()} users.")
    if generated:
        print(f"Generated password for all demo accounts (shown only once): {password}")
import upgrade_data  # map points and descriptions
