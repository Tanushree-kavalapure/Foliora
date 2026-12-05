import os
import re
import tempfile
import unittest

folder = tempfile.mkdtemp()
os.environ["BOOKLOOP_DB"] = os.path.join(folder, "test.db")
os.environ["SEED_PASSWORD"] = "test-only-password"
os.environ["BASE_URL"] = ""

import app as foliora  # noqa: E402


class AppTest(unittest.TestCase):
    def setUp(self):
        if os.path.exists(foliora.DB_PATH):
            os.remove(foliora.DB_PATH)
        foliora.init_db()
        foliora.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)

    def login(self, who, query=""):
        client = foliora.app.test_client()
        response = client.post("/login" + query, data={"email": f"{who}@bookloop.demo",
                                                       "password": "test-only-password"})
        self.assertEqual(response.status_code, 302)
        return client, response

    def one(self, sql):
        conn = foliora.db()
        value = conn.execute(sql).fetchone()[0]
        conn.close()
        return value

    def test_every_page_renders(self):
        client, _ = self.login("librarian")
        for url in ("/", "/books?q=code", "/book/1", "/dashboard", "/donate", "/my-books", "/admin",
                    "/recommendations?interest=fiction", "/impact", "/api/stats", "/map",
                    "/librarian/labels", "/librarian/labels?ids=1,2", "/librarian/scan"):
            self.assertEqual(client.get(url).status_code, 200, url)
        for url in ("/login", "/register"):
            self.assertEqual(foliora.app.test_client().get(url).status_code, 200, url)
        self.assertEqual(client.get("/book/999").status_code, 404)

    def test_register_donate_request_and_decide(self):
        member = foliora.app.test_client()
        member.post("/register", data={"name": "New", "email": "n@t.io", "password": "test-only-password"})
        member.post("/donate", data={"title": "Dune", "author": "Herbert"})
        self.assertEqual(self.one("SELECT COUNT(*) FROM books WHERE title='Dune'"), 1)
        member.post("/request/1/Borrow")
        librarian, _ = self.login("librarian")
        librarian.post("/admin/decision/1/approve")
        self.assertEqual(self.one("SELECT status FROM books WHERE id=1"), "Borrowed")
        librarian.post("/admin/decision/1/complete")
        self.assertEqual(self.one("SELECT status FROM books WHERE id=1"), "Available")

    def test_no_double_approval_and_return_button(self):
        librarian, _ = self.login("librarian")
        student, _ = self.login("student")
        other = foliora.app.test_client()
        other.post("/register", data={"name": "Two", "email": "two@t.io", "password": "test-only-password"})
        for kind in ("Borrow", "Exchange"):
            book = 1 if kind == "Borrow" else 2
            student.post(f"/request/{book}/{kind}")
            other.post(f"/request/{book}/{kind}")
        ids = {b: [r for r in self.rows(b)] for b in (1, 2)}
        for book, (a, b) in ids.items():
            librarian.post(f"/admin/decision/{a}/approve")
            librarian.post(f"/admin/decision/{b}/approve")
            self.assertEqual(self.one(f"SELECT status FROM transactions WHERE id={b}"), "Pending")
            self.assertIn(f"/admin/decision/{a}/complete".encode(), librarian.get("/admin").data)
            librarian.post(f"/admin/decision/{b}/complete")  # never approved, so refused
            self.assertEqual(self.one(f"SELECT status FROM transactions WHERE id={b}"), "Pending")
            librarian.post(f"/admin/decision/{a}/complete")
            librarian.post(f"/admin/decision/{a}/approve")  # already finished, so refused
            self.assertEqual(self.one(f"SELECT status FROM transactions WHERE id={a}"), "Completed")
            librarian.post(f"/admin/decision/{b}/approve")
            self.assertEqual(self.one(f"SELECT status FROM transactions WHERE id={b}"), "Approved")

    def rows(self, book):
        conn = foliora.db()
        found = [r[0] for r in conn.execute("SELECT id FROM transactions WHERE book_id=? ORDER BY id", (book,))]
        conn.close()
        return found

    def test_qr_and_scan(self):
        librarian, _ = self.login("librarian")
        self.assertEqual(librarian.get("/qr/1.png").mimetype, "image/png")
        self.assertEqual(librarian.get("/qr/999.png").status_code, 404)
        self.assertEqual(librarian.get("/librarian/scan?book_id=1").location, "/book/1")

    def test_map_and_permissions(self):
        student, _ = self.login("student")
        for url in ("/librarian/labels", "/librarian/scan", "/admin"):
            self.assertEqual(student.get(url).status_code, 302, url)
        place = {"name": "Annex", "lat": "15.9", "lng": "74.6"}
        student.post("/map/location", data=place)
        self.assertEqual(self.one("SELECT COUNT(*) FROM locations"), 3)
        librarian, _ = self.login("librarian")
        librarian.post("/map/location", data=place)
        librarian.post("/map/location", data={"name": "Bad", "lat": "999", "lng": "0"})
        self.assertEqual(self.one("SELECT COUNT(*) FROM locations"), 4)
        self.assertIn(b"Annex", librarian.get("/map").data)

    def test_security_fixes(self):
        for target in ("https://evil.example", "//evil.example", "/%5Cevil.example"):
            _, response = self.login("student", "?next=" + target)
            self.assertEqual(response.location, "/dashboard", target)
        _, response = self.login("student", "?next=/donate")
        self.assertEqual(response.location, "/donate")
        foliora.app.config["WTF_CSRF_ENABLED"] = True
        client = foliora.app.test_client()
        self.assertEqual(client.post("/login", data={}).status_code, 400)
        token = re.search(r'name="csrf_token" value="([^"]+)"', client.get("/login").get_data(as_text=True)).group(1)
        response = client.post("/login", data={"email": "student@bookloop.demo",
                                               "password": "test-only-password", "csrf_token": token})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(client.get("/logout").status_code, 405)


if __name__ == "__main__":
    unittest.main()
