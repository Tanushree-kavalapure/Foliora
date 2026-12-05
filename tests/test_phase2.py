import io
import unittest
from app.models import Copy, ExchangeListing, ExchangeRequest, Notification
from tests import test_phase1


class Phase2(unittest.TestCase):
    setUp, client, get = test_phase1.Phase1.setUp, test_phase1.Phase1.client, test_phase1.Phase1.get

    def count(self, model, **filters):
        with self.app.app_context():
            return model.query.filter_by(**filters).count()

    def list_book(self, email, title):
        client = self.client(email)
        client.post("/exchanges/list", data={"title": title, "author": "A", "genre": "Fiction",
                                             "language": "English", "condition": "Good"})
        return client

    def test_exchange_swaps_ownership_only_after_both_confirm(self):
        owner, asker = self.list_book("m1@t.io", "One"), self.list_book("m2@t.io", "Two")
        asker.post("/exchanges/listings/1/request", data={"offered_id": 2})
        asker.post("/exchanges/requests/1/accept")  # only the owner may accept
        self.assertEqual(self.get(ExchangeRequest).status, "pending")
        owner.post("/exchanges/requests/1/accept", data={"meet_note": "Library"})
        owner.post("/exchanges/requests/1/confirm")
        self.assertEqual(self.get(Copy, 1).owner_id, 1)
        asker.post("/exchanges/requests/1/confirm")
        self.assertEqual((self.get(Copy, 1).owner_id, self.get(Copy, 2).owner_id), (2, 1))
        self.assertEqual(self.count(ExchangeListing, status="closed"), 2)
        for client in (owner, asker):
            for url in ("/exchanges/", "/exchanges/mine", "/books/1", "/passport/1", "/books"):
                self.assertEqual(client.get(url).status_code, 200, url)
        self.assertIn(b"completed", owner.get("/exchanges/mine").data)

    def test_personal_book_cannot_be_borrowed(self):
        self.list_book("m1@t.io", "Mine")
        self.client("m2@t.io").post("/borrow/1")
        self.assertEqual(self.get(Copy).status, "personal")

    def test_import_is_all_or_nothing_and_export_is_safe(self):
        librarian = self.client("lib@t.io")

        def upload(text):
            librarian.post("/librarian/inventory/import", data={
                "institution_id": 1, "file": (io.BytesIO(text.encode()), "b.csv")})

        upload("title,author,genre,copies\nGood,A,G,2\nBad,A,,1\n")
        self.assertEqual(self.count(Copy), 0)
        upload("title,author,genre,copies\n=SUM(1),A,G,2\n")
        self.assertEqual(self.count(Copy), 2)
        self.client("m1@t.io").post("/borrow/1")
        export = librarian.get("/librarian/transactions.csv?type=Borrow").data.decode()
        self.assertIn("'=SUM(1)", export)
        librarian.post("/librarian/inventory/1/remove")  # borrowed, so refused
        librarian.post("/librarian/inventory/2/remove")
        self.assertEqual((self.get(Copy, 1).status, self.get(Copy, 2).status), ("borrowed", "removed"))
        for url in ("/librarian/inventory", "/librarian/inventory/1", "/librarian/transactions"):
            self.assertEqual(librarian.get(url).status_code, 200, url)

    def test_librarian_limited_to_own_institution(self):
        other = self.client("other@t.io")  # institution 2
        response = other.post("/librarian/inventory/add", data={
            "institution_id": 1, "title": "T", "author": "A", "genre": "G"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client("m1@t.io").get("/librarian/inventory").status_code, 403)

    def test_notifications_marked_read(self):
        self.list_book("m1@t.io", "One")
        self.list_book("m2@t.io", "Two").post("/exchanges/listings/1/request", data={"offered_id": 2})
        self.assertEqual(self.count(Notification, read=False), 1)
        self.client("m1@t.io").get("/notifications")
        self.assertEqual(self.count(Notification, read=False), 0)


if __name__ == "__main__":
    unittest.main()
