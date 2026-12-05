# Foliora
*One platform. Multiple communities. Unlimited stories.*

A responsive Flask + SQLite prototype for community book discovery, donations, borrowing, exchanges, QR book passports, librarian approvals and transparent content-based recommendations.

## Run on Windows
Double-click `run_windows.bat`, or in PowerShell:
```powershell
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
copy .env.example .env      # then set BOOKLOOP_SECRET and SEED_PASSWORD
.venv\Scripts\python app.py
```
Open http://127.0.0.1:5000

## Demo accounts
`student@bookloop.demo` and `librarian@bookloop.demo`. Both use `SEED_PASSWORD`, set before the
first start. If it is empty, a password is generated and printed once in the terminal.

## Tests
`.venv\Scripts\python -m unittest discover tests`

## What works
- Registration and secure password hashing
- Student and librarian sessions
- Searchable book catalogue and category filtering
- Donation form
- Borrow and exchange requests
- Librarian approve / reject / complete workflow
- Per-book QR code pointing to its detail/passport page
- Local, explainable keyword-based recommendation engine (no external AI API key required)
- Community activity feed and impact dashboard
- SQLite persistence
- Map of book locations; librarians set coordinates (the starting ones are approximate demo values)
- Printable QR labels and camera scanning for librarians

## Important prototype notes
- The recommendation feature is a local content-matching engine, not a call to a large language model. In a viva, describe it accurately as a lightweight AI-inspired/content-based recommendation prototype.
- Book covers use Open Library cover URLs and need internet access. The site has a visual fallback if a cover is unavailable.
- This is a college demonstration prototype. Before production use, add email verification, rate limiting, stronger deployment configuration, privacy review, backups, and a proper lending/late-return policy.


The map and scanner load Leaflet, OpenStreetMap and html5-qrcode from the internet. Camera scanning works on localhost or HTTPS.
