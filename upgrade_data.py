"""Add approximate map points and book descriptions for the demo data. Safe to run again."""
from app import create_app, db
from app.models import Book, Institution
from app.models_phase3 import Location

POINTS = {"SGBIT Library": (15.85, 74.55), "City Public School": (15.865, 74.50),
          "Community Shelf": (15.36, 75.12)}  # approximate, for the demo only

ABOUT = {
    "Clean Code": "Writing readable, maintainable software; programming practices.",
    "Python Crash Course": "Beginner introduction to Python programming with projects.",
    "Introduction to Algorithms": "Algorithms, data structures and problem solving.",
    "The Pragmatic Programmer": "Practical advice for software developers and their careers.",
    "Head First Java": "Visual beginner guide to Java programming.",
    "Computer Networks": "How networks and internet protocols work.",
    "The Alchemist": "A shepherd follows his dream; an inspiring tale about purpose.",
    "Malgudi Days": "Short stories of everyday life in a small Indian town.",
    "The Guide": "A tour guide's transformation; Indian novel.",
    "To Kill a Mockingbird": "Childhood, justice and prejudice in an American town.",
    "Animal Farm": "A political fable about power on a farm.",
    "The Little Prince": "A gentle fable about friendship, for children and adults.",
    "Wings of Fire": "Motivating autobiography of an Indian scientist and president.",
    "The Story of My Experiments with Truth": "Gandhi's autobiography about truth and non-violence.",
    "Steve Jobs": "Biography of the Apple co-founder, technology and design.",
    "I Am Malala": "A girl's fight for education.",
    "Playing It My Way": "A cricketer's autobiography about sport and practice.",
    "The Diary of a Young Girl": "A teenager's wartime diary.",
    "A Brief History of Time": "Cosmology, black holes and the universe, by a physicist.",
    "Cosmos": "Astronomy and the story of science.",
    "The Selfish Gene": "Evolution seen from the gene.",
    "Silent Spring": "A scientist's warning about pesticides and the environment.",
    "The Gene": "History of genetics and heredity.",
    "Six Easy Pieces": "Physics basics explained by a famous scientist.",
    "Atomic Habits": "Building good habits and breaking bad ones; motivation.",
    "Ikigai": "Finding purpose and a long, happy life.",
    "Deep Work": "Focus and concentration for study and work.",
    "Mindset": "How a growth mindset helps learning.",
    "The 7 Habits of Highly Effective People": "Personal effectiveness and leadership.",
    "The Psychology of Money": "How behaviour shapes saving, wealth and investing.",
}

app = create_app()
with app.app_context():
    for place in Institution.query:
        if place.name in POINTS and not db.session.get(Location, place.id):
            db.session.add(Location(institution_id=place.id, lat=POINTS[place.name][0],
                                    lng=POINTS[place.name][1]))
    for book in Book.query:
        generic = f"A {book.genre.lower()} book by {book.author}."
        if book.title in ABOUT and book.description in ("", None, generic):
            book.description = ABOUT[book.title]
    db.session.commit()
    print("Demo map points and descriptions are in place.")
