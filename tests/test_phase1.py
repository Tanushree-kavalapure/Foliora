import unittest
from datetime import date, timedelta
from app import create_app, db
from app.models import Book, BorrowRecord, Copy, Donation, Institution, Notification, Reservation, User


class Phase1(unittest.TestCase):
    def setUp(self):
        self.app = create_app({"TESTING": True, "WTF_CSRF_ENABLED": False,
                               "SQLALCHEMY_DATABASE_URI": "sqlite://"})
        with self.app.app_context():
            db.drop_all()
            db.create_all()
            a, b = Institution(name="A", city="X"), Institution(name="B", city="Y")
            db.session.add_all([a, b])
            db.session.flush()
            for email, role, inst in (("m1@t.io", "member", a), ("m2@t.io", "member", a),
                                      ("lib@t.io", "librarian", a), ("other@t.io", "librarian", b)):
                user = User(name=email, email=email, role=role, city="X", institution_id=inst.id)
                user.set_password("password123")
                db.session.add(user)
            db.session.commit()

    def client(self, email):
        client = self.app.test_client()
        client.post("/login", data={"email": email, "password": "password123"})
        return client

    def get(self, model, ident=1):
        with self.app.app_context():
            return db.session.get(model, ident)

    def donate_and_approve(self):
        self.client("m1@t.io").post("/donate", data={
            "title": "T", "author": "A", "genre": "Fiction", "language": "English", "condition": "Good"})
        self.client("lib@t.io").post("/librarian/verify/1", data={"action": "approve", "institution_id": 1})

    def test_register_creates_member_and_rejects_duplicates(self):
        data = {"name": "N", "city": "X", "email": "n@t.io", "password": "password123", "role": "admin"}
        self.assertEqual(self.app.test_client().post("/register", data=data).status_code, 302)
        self.assertEqual(self.app.test_client().post("/register", data=data).status_code, 200)
        with self.app.app_context():
            self.assertEqual(User.query.filter_by(email="n@t.io").one().role, "member")

    def test_open_redirect_blocked(self):
        response = self.app.test_client().post("/login?next=https://evil.example",
                                               data={"email": "m1@t.io", "password": "password123"})
        self.assertEqual(response.headers["Location"], "/dashboard")

    def test_csrf_is_enforced(self):
        self.app.config["WTF_CSRF_ENABLED"] = True
        response = self.app.test_client().post("/login", data={"email": "m1@t.io", "password": "password123"})
        self.assertEqual(response.status_code, 400)

    def test_permissions(self):
        member = self.client("m1@t.io")
        for url in ("/librarian/verify", "/librarian/loans", "/admin/"):
            self.assertEqual(member.get(url).status_code, 403)

    def test_donate_borrow_reserve_return(self):
        self.donate_and_approve()
        self.assertEqual(self.get(Donation).status, "Approved")
        first, second = self.client("m1@t.io"), self.client("m2@t.io")
        first.post("/borrow/1")
        self.assertEqual(self.get(BorrowRecord).due_on, date.today() + timedelta(days=14))
        second.post("/reserve/1")
        first.post("/loans/1/extend")
        self.assertFalse(self.get(BorrowRecord).extended)  # someone is waiting
        self.assertEqual(self.client("other@t.io").post(
            "/librarian/loans/1/return", data={"condition": "Good"}).status_code, 403)
        self.client("lib@t.io").post("/librarian/loans/1/return", data={"condition": "Fair"})
        self.assertEqual(self.get(Copy).status, "on_hold")
        self.assertEqual(self.get(Reservation).status, "ready")
        first.post("/borrow/1")  # held for the second reader
        self.assertEqual(self.get(Copy).status, "on_hold")
        second.post("/borrow/1")
        self.assertEqual(self.get(Copy).status, "borrowed")
        self.assertEqual(self.get(Reservation).status, "done")
        with self.app.app_context():
            self.assertGreaterEqual(Notification.query.count(), 2)

    def test_borrow_limit(self):
        with self.app.app_context():
            for n in range(4):
                db.session.add(Copy(book=Book(title=f"B{n}", author="A", genre="G"), institution_id=1))
            db.session.commit()
        member = self.client("m1@t.io")
        for copy_id in range(1, 5):
            member.post(f"/borrow/{copy_id}")
        with self.app.app_context():
            self.assertEqual(BorrowRecord.query.count(), 3)

    def test_pages_render(self):
        self.donate_and_approve()
        member = self.client("m1@t.io")
        member.post("/borrow/1")
        for url in ("/", "/about", "/books?available=1&institution=1", "/books/1", "/passport/1",
                    "/dashboard", "/donate", "/my-donations", "/notifications", "/profile", "/api/books"):
            self.assertEqual(member.get(url).status_code, 200, url)
        for url in ("/librarian/verify", "/librarian/loans"):
            self.assertEqual(self.client("lib@t.io").get(url).status_code, 200, url)


if __name__ == "__main__":
    unittest.main()
