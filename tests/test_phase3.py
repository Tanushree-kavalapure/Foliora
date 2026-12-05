import io
import tempfile
import unittest
from datetime import date, timedelta
from unittest import mock
from app import db
from app.models import Book, BorrowRecord, Copy
from app.models_phase3 import AIReport, Drive
from app.blueprints import donations
from app.services import ai
from tests import test_phase1

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 20


class Phase3(unittest.TestCase):
    client, get = test_phase1.Phase1.client, test_phase1.Phase1.get

    def setUp(self):
        test_phase1.Phase1.setUp(self)
        folder = tempfile.TemporaryDirectory()  # keep test uploads out of the real instance folder
        self.addCleanup(folder.cleanup)
        patcher = mock.patch.object(donations, "upload_dir", return_value=folder.name)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.app.config["ANTHROPIC_API_KEY"] = ""  # never call the real API in tests
        with self.app.app_context():
            book = Book(title="Wings of Fire", author="Kalam", genre="Biography",
                        description="Motivating scientist autobiography")
            db.session.add(Copy(book=book, institution_id=1))
            db.session.commit()

    def donate(self, **extra):
        data = {"title": "T", "author": "A", "genre": "Fiction", "language": "English",
                "condition": "Good", **extra}
        self.client("m1@t.io").post("/donate", data=data)

    def photos(self):
        return [(io.BytesIO(PNG), "a.png"), (io.BytesIO(PNG), "b.png")]

    def test_search_falls_back_without_ai(self):
        page = self.client("m1@t.io").get("/discover?q=motivating+scientist").data
        self.assertIn(b"Wings of Fire", page)
        self.assertIn(b"keyword", page)

    def test_ai_results_ignore_unknown_ids(self):
        with mock.patch.object(ai, "rank_books", return_value=[
                {"id": 999, "reason": "phantom-reason"}, {"id": 1, "reason": "great pick"}]):
            page = self.client("m1@t.io").get("/discover?q=x").data
        self.assertIn(b"great pick", page)
        self.assertNotIn(b"phantom-reason", page)

    def test_condition_report_is_advisory(self):
        result = {"grade": "Poor", "issues": ["torn cover"], "confidence": 0.8}
        with mock.patch.object(ai, "check_condition", return_value=result):
            self.donate(photos=self.photos())
        librarian = self.client("lib@t.io")
        self.assertIn(b"torn cover", librarian.get("/librarian/verify").data)
        self.assertEqual(librarian.get("/donations/1/photo/0").status_code, 200)
        self.assertEqual(self.client("m2@t.io").get("/donations/1/photo/0").status_code, 403)
        librarian.post("/librarian/verify/1", data={"action": "approve", "institution_id": 1})
        self.assertEqual(self.get(Copy, 2).condition, "Good")  # AI never overrides
        self.assertEqual(self.get(AIReport).copy_id, 2)

    def test_drive_counts_only_approved(self):
        librarian = self.client("lib@t.io")
        librarian.post("/librarian/drives/new", data={
            "title": "Village", "place": "Gate", "goal": 5, "institution_id": 1,
            "deadline": str(date.today() + timedelta(days=9))})
        self.assertEqual(self.get(Drive).goal, 5)
        self.donate(drive_id=1)
        self.assertIn(b"0 of 5", librarian.get("/drives").data)
        librarian.post("/librarian/verify/1", data={"action": "approve"})
        self.assertIn(b"1 of 5", librarian.get("/drives").data)

    def test_scan_desk_issue_and_permissions(self):
        librarian = self.client("lib@t.io")
        librarian.post("/librarian/copy/1/issue", data={"email": "m1@t.io"})
        self.assertEqual(self.get(BorrowRecord).user_id, 1)
        self.assertEqual(self.client("other@t.io").get("/librarian/copy/1").status_code, 403)
        self.assertEqual(librarian.get("/qr/1.png").mimetype, "image/png")

    def test_matching_clubs_and_pages(self):
        for email, title, genre, want in (("m1@t.io", "One", "Fiction", "Science"),
                                          ("m2@t.io", "Two", "Science", "Fiction")):
            self.client(email).post("/exchanges/list", data={
                "title": title, "author": "A", "genre": genre, "language": "English",
                "condition": "Good", "wishlist_genres": want})
        member = self.client("m1@t.io")
        self.assertIn(b"100%", member.get("/matches").data)
        member.post("/clubs", data={"name": "Readers"})
        self.assertEqual(self.client("m2@t.io").post(
            "/clubs/1/post", data={"text": "hi"}).status_code, 403)
        member.post("/clubs/1/post", data={"text": "hello all"})
        member.post("/books/1/review", data={"rating": 5, "text": "fine"})
        member.post("/books/1/wishlist")
        member.post("/preferences", data={"genres": ["Biography"]})
        member.post("/borrow/1")
        for url in ("/", "/dashboard", "/discover", "/map", "/wishlist", "/clubs", "/clubs/1",
                    "/drives", "/donate", "/books/1", "/passport/1",
                    "/books?km=5&lat=15&lng=74", "/preferences"):
            self.assertEqual(member.get(url).status_code, 200, url)
        librarian = self.client("lib@t.io")
        for url in ("/librarian/analytics", "/librarian/analytics.csv", "/librarian/labels",
                    "/librarian/scan", "/librarian/copy/1", "/librarian/drives/new"):
            self.assertEqual(librarian.get(url).status_code, 200, url)


if __name__ == "__main__":
    unittest.main()
