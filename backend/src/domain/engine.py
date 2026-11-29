from sqlalchemy import Engine

from .alternatives import next_start
from .constraints import book, create
from .inputs import Payload
from .overlap import clashes


def compute(payload: Payload, db: Engine):
    accepted, rejected, calendar = [], [], []
    with db.begin() as connection:
        create(connection)
        fixed_clashes = []
        for row in payload.fixed:
            blockers = clashes(row, accepted)
            if book(connection, row):
                assert not blockers
                accepted.append(row)
            else:
                assert blockers
                fixed_clashes.append({"code": row.code, "blockers": blockers})
        if fixed_clashes:
            return {"state": "invalid_fixed_calendar", "fixed_conflicts": fixed_clashes, "calendar": [], "deferred": []}
        calendar.extend(row.model_dump() | {"kind": "fixed"} for row in accepted)
        for row in sorted(payload.requests, key=lambda r: (-r.priority, r.code)):
            blockers = clashes(row, accepted)
            inserted = book(connection, row)
            assert inserted == (not blockers), "GiST and Python disagree about a collision"
            if inserted:
                accepted.append(row)
                calendar.append(row.model_dump() | {"kind": "observation"})
            else:
                rejected.append((row, blockers))
    return {
        "state": "ready_for_review", "fixed_conflicts": [], "calendar": calendar,
        "deferred": [{"code": row.code, "blockers": blockers, "next_start_min": next_start(row, accepted)}
                     for row, blockers in rejected],
    }
