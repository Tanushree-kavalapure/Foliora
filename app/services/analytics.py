"""Impact figures. The environmental numbers are rough, stated estimates, not measurements."""
from collections import Counter
from ..models import BorrowRecord, Donation, ExchangeRequest, Institution

PAPER_KG_PER_BOOK = 0.4   # assumed weight of one book
CO2_KG_PER_BOOK = 2.5     # assumed emissions avoided per reuse


def report(institution_id=None, start=None, end=None):
    def inside(day):
        return day is not None and (not start or day >= start) and (not end or day <= end)

    loans = [x for x in BorrowRecord.query
             if inside(x.borrowed_on) and (not institution_id or x.copy.institution_id == institution_id)]
    donations = [d for d in Donation.query.filter_by(status="Approved")
                 if inside(d.created_at.date()) and (not institution_id or d.institution_id == institution_id)]
    swaps = [] if institution_id else [x for x in ExchangeRequest.query.filter_by(status="completed")
                                       if inside(x.completed_on)]
    months = sorted({f"{x.borrowed_on:%Y-%m}" for x in loans} | {f"{d.created_at:%Y-%m}" for d in donations})
    borrowed = Counter(f"{x.borrowed_on:%Y-%m}" for x in loans)
    donated = Counter(f"{d.created_at:%Y-%m}" for d in donations)
    returned = sum(1 for x in loans if x.returned_on)
    active = {x.user_id for x in loans} | {d.donor_id for d in donations}
    for swap in swaps:
        active |= {swap.requester_id, swap.listing.owner_id}
    reused = len(loans) + 2 * len(swaps)
    places = Institution.query.all()
    if institution_id:
        places = [p for p in places if p.id == institution_id]
    return {
        "cards": {
            "Books reused": reused,
            "Books donated": len(donations),
            "Readers who borrowed": len({x.user_id for x in loans}),
            "Books exchanged": 2 * len(swaps),
            "Active users": len(active),
            "Return rate (%)": round(100 * returned / len(loans)) if loans else 0,
            "Overdue now": sum(1 for x in loans if x.overdue),
            "Paper saved (kg, est.)": round(reused * PAPER_KG_PER_BOOK, 1),
            "CO2 saved (kg, est.)": round(reused * CO2_KG_PER_BOOK, 1),
        },
        "months": months,
        "donated": [donated[m] for m in months],
        "borrowed": [borrowed[m] for m in months],
        "genres": Counter(x.copy.book.genre for x in loans).most_common(8),
        "institutions": [(p.name, sum(1 for x in loans if x.copy.institution_id == p.id),
                          sum(1 for d in donations if d.institution_id == p.id)) for p in places],
    }


def mine(user_id):
    swaps = [x for x in ExchangeRequest.query.filter_by(status="completed")
             if user_id in (x.requester_id, x.listing.owner_id)]
    return {"Books shared": Donation.query.filter_by(donor_id=user_id, status="Approved").count() + len(swaps),
            "Books borrowed": BorrowRecord.query.filter_by(user_id=user_id).count(),
            "Books returned": BorrowRecord.query.filter(BorrowRecord.user_id == user_id,
                                                        BorrowRecord.returned_on.isnot(None)).count()}
