# Foliora
*One platform. Multiple communities. Unlimited stories.*

All three phases: accounts and roles, catalogue, donation with verification, borrow / return / reserve,
exchange, notifications, inventory, transaction log, and the seven special features with map, clubs and drives.

## Folder structure
    Foliora/
      config.py  run.py  seed.py  requirements.txt  .env.example
      app/
        __init__.py  models.py
        blueprints/  auth, catalogue, donations, circulation, admin, exchanges, manage, common
        services/    library, exchange, inventory, email
        templates/   static/css  static/js
      tests/test_phase1.py  tests/test_phase2.py

## Setup (Windows PowerShell, inside Foliora)
    git clone https://github.com/Tanushree-kavalapure/Foliora
    cd Foliora
    py -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    copy .env.example .env      # then set SECRET_KEY and SEED_PASSWORD
    .venv\Scripts\python seed.py
    .venv\Scripts\python run.py

Open http://127.0.0.1:5000

Upgrading a Phase 1 database (keeps your data): `.venv\Scripts\python migrate.py`

Daily due-date check: `.venv\Scripts\flask --app run reminders` (schedule it with Windows Task Scheduler).

## Demo accounts (local use only)
Before running `seed.py`, set `SEED_PASSWORD` (8+ characters) in `.env`. All demo accounts use it.
If it is empty, `seed.py` generates a random password and prints it once.

`member1..4@bookloop.demo`, `librarian1..4@bookloop.demo`, `admin1..4@bookloop.demo`.
Librarians 1 and 4 manage SGBIT Library, 2 City Public School, 3 Community Shelf.

## Design decisions
- Public registration always creates a member. An admin grants librarian access.
- A returned copy is held for the first person in the reservation queue.
- The public passport page shows events and places, not readers' names.

## Tests
    .venv\Scripts\python -m unittest discover -s tests -t .

## Test checklist
| Flow | Phase | Check |
|---|---|---|
| Register / login | 1 | Register, sign out, sign in |
| Donate -> verify | 1 | Member donates; librarian approves; copy appears |
| Borrow -> return | 1 | Member borrows; librarian confirms return |
| Reserve queue | 1 | Second member reserves; copy is held on return |
| Exchange | 2 | Both list a book; request, accept, both confirm |
| QR scan | 3 | Print labels; scan with camera or type copy number |
| AI search | 3 | Discover page; keyword fallback without a key |
| Analytics | 3 | Charts, date filter, CSV export, print to PDF |

## Upgrading from Phase 2
    .venv\Scripts\python -m pip install -r requirements.txt
    .venv\Scripts\python upgrade_data.py

## AI features
Put `ANTHROPIC_API_KEY` in `.env` (paid usage). Used for: natural-language search, cover identification and
condition grading (model `claude-opus-5-5`, 20 calls per user per hour). Without it, search uses TF-IDF,
cover identification is off and condition photos are reviewed by the librarian only.
Recommendations and exchange matching are local scoring rules, not AI model calls.

## Limits
- Charts, maps and the scanner load libraries from public CDNs, so they need internet.
- Phone cameras need HTTPS (or localhost) to scan.
- Three-way exchange loops are suggested only, not recorded.
- PDF export is the browser's print-to-PDF.

## Data relationships
Institution 1-n User, Copy, Drive, Club; Book 1-n Copy, Reservation, Review, Wishlist;
Copy 1-n BorrowRecord, PassportEvent, ExchangeListing; ExchangeListing 1-n ExchangeRequest;
Donation 1-1 AIReport, DriveDonation; Club 1-n ClubMember, ClubPost; Drive 1-n DriveParticipant.

## Exchange rules
- Member-listed books are not librarian-verified and cannot be borrowed.
- Librarians see their own institution's log; member-to-member exchanges appear for admins only.

## Screenshots to capture
Home, catalogue, book detail, donation form, verification queue, loans, member dashboard, passport.
