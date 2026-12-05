"""Phase 3 tables. All are new tables, so existing databases need no migration."""
from datetime import datetime
from . import db
from .models import Book, Institution, User


def pk():
    return db.Column(db.Integer, primary_key=True)


def ref(target, **kw):
    return db.Column(db.ForeignKey(target), index=True, **kw)


class Location(db.Model):
    institution_id = db.Column(db.ForeignKey("institution.id"), primary_key=True)
    lat = db.Column(db.Float, nullable=False)
    lng = db.Column(db.Float, nullable=False)
    institution = db.relationship(Institution)


class Preference(db.Model):
    user_id = db.Column(db.ForeignKey("user.id"), primary_key=True)
    genres = db.Column(db.String(300), default="")
    language = db.Column(db.String(40), default="")
    interests = db.Column(db.String(300), default="")


class Wishlist(db.Model):
    id = pk()
    user_id = ref("user.id", nullable=False)
    book_id = ref("book.id", nullable=False)
    book = db.relationship(Book)
    __table_args__ = (db.UniqueConstraint("user_id", "book_id"),)


class Review(db.Model):
    id = pk()
    user_id = ref("user.id", nullable=False)
    book_id = ref("book.id", nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    text = db.Column(db.String(500), default="")
    user = db.relationship(User)
    __table_args__ = (db.UniqueConstraint("user_id", "book_id"),)


class Club(db.Model):
    id = pk()
    name = db.Column(db.String(100), nullable=False, unique=True)
    topic = db.Column(db.String(80), default="")
    description = db.Column(db.String(500), default="")
    current_book = db.Column(db.String(200), default="")
    meeting_on = db.Column(db.Date)
    owner_id = ref("user.id", nullable=False)
    institution_id = ref("institution.id")
    institution = db.relationship(Institution)
    members = db.relationship("ClubMember", cascade="all, delete-orphan")
    posts = db.relationship("ClubPost", order_by="ClubPost.id", cascade="all, delete-orphan")


class ClubMember(db.Model):
    id = pk()
    club_id = ref("club.id", nullable=False)
    user_id = ref("user.id", nullable=False)
    user = db.relationship(User)
    __table_args__ = (db.UniqueConstraint("club_id", "user_id"),)


class ClubPost(db.Model):
    id = pk()
    club_id = ref("club.id", nullable=False)
    user_id = ref("user.id", nullable=False)
    text = db.Column(db.String(500), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.now)
    user = db.relationship(User)


class Drive(db.Model):
    id = pk()
    title = db.Column(db.String(150), nullable=False)
    description = db.Column(db.String(500), default="")
    goal = db.Column(db.Integer, nullable=False)
    deadline = db.Column(db.Date, nullable=False)
    place = db.Column(db.String(150), nullable=False)
    lat = db.Column(db.Float)
    lng = db.Column(db.Float)
    institution_id = ref("institution.id", nullable=False)
    institution = db.relationship(Institution)


class DriveParticipant(db.Model):
    id = pk()
    drive_id = ref("drive.id", nullable=False)
    user_id = ref("user.id", nullable=False)
    __table_args__ = (db.UniqueConstraint("drive_id", "user_id"),)


class DriveDonation(db.Model):
    donation_id = db.Column(db.ForeignKey("donation.id"), primary_key=True)
    drive_id = ref("drive.id", nullable=False)


class AIReport(db.Model):
    id = pk()
    donation_id = ref("donation.id", nullable=False)
    copy_id = ref("copy.id")  # set when the donation is approved
    photos = db.Column(db.String(300), default="")
    grade = db.Column(db.String(20), default="")  # empty if no AI analysis ran
    issues = db.Column(db.String(500), default="")
    confidence = db.Column(db.Float)
