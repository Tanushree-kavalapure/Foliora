"""Database models. Relationships:
Institution 1-n User, Copy | Book (title) 1-n Copy (physical) | Copy 1-n BorrowRecord, PassportEvent
Book 1-n Reservation | User 1-n Donation, BorrowRecord, Reservation, Notification
"""
from datetime import date, datetime
from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash
from . import db

CONDITIONS = ("Like New", "Good", "Fair", "Poor")


class Institution(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), unique=True, nullable=False)
    city = db.Column(db.String(80), nullable=False)


class User(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(160), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="member")  # member|librarian|admin
    city = db.Column(db.String(80), default="")
    institution_id = db.Column(db.ForeignKey("institution.id"))
    institution = db.relationship(Institution)

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        return check_password_hash(self.password_hash, password)


class Book(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False, index=True)
    author = db.Column(db.String(160), nullable=False, index=True)
    isbn = db.Column(db.String(20), default="", index=True)
    genre = db.Column(db.String(60), nullable=False, index=True)
    language = db.Column(db.String(40), nullable=False, default="English", index=True)
    description = db.Column(db.Text, default="")
    copies = db.relationship("Copy", back_populates="book")

    @property
    def available_count(self):
        return sum(c.status == "available" for c in self.copies)

    @property
    def library_copies(self):
        return [c for c in self.copies if not c.owner_id and c.status != "removed"]


class Copy(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.ForeignKey("book.id"), nullable=False, index=True)
    institution_id = db.Column(db.ForeignKey("institution.id"), index=True)  # empty for personal books
    owner_id = db.Column(db.ForeignKey("user.id"), index=True)  # set for member-owned books
    condition = db.Column(db.String(20), default="Good")
    status = db.Column(db.String(20), default="available", index=True)  # available|borrowed|on_hold|removed|personal
    book = db.relationship(Book, back_populates="copies")
    institution = db.relationship(Institution)
    events = db.relationship("PassportEvent", order_by="PassportEvent.id")


class Donation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    donor_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    title = db.Column(db.String(200), nullable=False)
    author = db.Column(db.String(160), nullable=False)
    isbn = db.Column(db.String(20), default="")
    genre = db.Column(db.String(60), nullable=False)
    language = db.Column(db.String(40), nullable=False)
    condition = db.Column(db.String(20), nullable=False)
    cover_file = db.Column(db.String(80), default="")
    institution_id = db.Column(db.ForeignKey("institution.id"))  # empty = any
    status = db.Column(db.String(30), default="Submitted", index=True)
    notes = db.Column(db.Text, default="")
    created_at = db.Column(db.DateTime, default=datetime.now)
    donor = db.relationship(User)
    institution = db.relationship(Institution)


class BorrowRecord(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    copy_id = db.Column(db.ForeignKey("copy.id"), nullable=False, index=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    borrowed_on = db.Column(db.Date, default=date.today)
    due_on = db.Column(db.Date, nullable=False, index=True)
    returned_on = db.Column(db.Date)
    extended = db.Column(db.Boolean, default=False)
    copy = db.relationship(Copy)
    user = db.relationship(User)

    @property
    def overdue(self):
        return self.returned_on is None and self.due_on < date.today()


class Reservation(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    book_id = db.Column(db.ForeignKey("book.id"), nullable=False, index=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    status = db.Column(db.String(20), default="waiting")  # waiting|ready|done|cancelled
    copy_id = db.Column(db.ForeignKey("copy.id"))  # set when a copy is held
    created_at = db.Column(db.DateTime, default=datetime.now)
    book = db.relationship(Book)
    user = db.relationship(User)
    copy = db.relationship(Copy)


class PassportEvent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    copy_id = db.Column(db.ForeignKey("copy.id"), nullable=False, index=True)
    event_type = db.Column(db.String(40), nullable=False)
    actor_id = db.Column(db.ForeignKey("user.id"))
    notes = db.Column(db.String(255), default="")
    created_at = db.Column(db.DateTime, default=datetime.now)


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    message = db.Column(db.String(255), nullable=False)
    read = db.Column(db.Boolean, nullable=False, default=False)
    created_at = db.Column(db.DateTime, default=datetime.now)


class ExchangeListing(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    copy_id = db.Column(db.ForeignKey("copy.id"), nullable=False, index=True)
    owner_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    wishlist_genres = db.Column(db.String(200), default="")
    wishlist_titles = db.Column(db.String(200), default="")
    status = db.Column(db.String(20), default="open", index=True)  # open|pending|closed
    copy = db.relationship(Copy)
    owner = db.relationship(User)


class ExchangeRequest(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    listing_id = db.Column(db.ForeignKey("exchange_listing.id"), nullable=False, index=True)
    offered_id = db.Column(db.ForeignKey("exchange_listing.id"), nullable=False, index=True)
    requester_id = db.Column(db.ForeignKey("user.id"), nullable=False, index=True)
    status = db.Column(db.String(20), default="pending", index=True)
    owner_confirmed = db.Column(db.Boolean, default=False)
    requester_confirmed = db.Column(db.Boolean, default=False)
    meet_note = db.Column(db.String(255), default="")
    created_at = db.Column(db.DateTime, default=datetime.now)
    completed_on = db.Column(db.Date)
    listing = db.relationship(ExchangeListing, foreign_keys=[listing_id])
    offered = db.relationship(ExchangeListing, foreign_keys=[offered_id])
    requester = db.relationship(User)
