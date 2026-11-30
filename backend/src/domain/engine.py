from sqlalchemy import Engine

from src.constants import ADJUDICATION_BATCH
from src.encoding import now_ms

from .alternatives import next_start
from .checkpoints import load, save
from .constraints import book, create
from .inputs import Payload
from .overlap import clashes


def compute(payload: Payload, db: Engine, run_id: str | None = None,
            claim: str | None = None, clock=now_ms):
    """Adjudicate the request queue.

    Without an owning claim the whole batch is computed in one preview
    transaction.  With a claim, every batch of decisions is committed together
    with a lease renewal, so an interrupted run resumes from saved adjudications.
    """
    if run_id is None or claim is None:
        return _preview(payload, db)
    return _durable(payload, db, run_id, claim, clock)


def ordered(payload: Payload):
    return sorted(payload.requests, key=lambda r: (-r.priority, r.code))


def accept(connection, row, accepted):
    blockers = clashes(row, accepted)
    inserted = book(connection, row)
    assert inserted == (not blockers), "GiST and Python disagree about a collision"
    if inserted:
        accepted.append(row)
    return inserted, blockers


def _preview(payload: Payload, db: Engine):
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
        for row in ordered(payload):
            inserted, blockers = accept(connection, row, accepted)
            if inserted:
                calendar.append(row.model_dump() | {"kind": "observation"})
            else:
                rejected.append((row, blockers))
    return {
        "state": "ready_for_review", "fixed_conflicts": [], "calendar": calendar,
        "deferred": [{"code": row.code, "blockers": blockers, "next_start_min": next_start(row, accepted)}
                     for row, blockers in rejected],
    }


def _durable(payload: Payload, db: Engine, run_id: str, claim: str, clock):
    with db.connect() as connection:
        create(connection, keep=True)
        stored = load(connection, run_id)

        fixed, fixed_clashes = [], []
        for row in payload.fixed:
            inserted, blockers = accept(connection, row, fixed)
            if not inserted:
                fixed_clashes.append({"code": row.code, "blockers": blockers})
        if fixed_clashes:
            return {"state": "invalid_fixed_calendar", "fixed_conflicts": fixed_clashes, "calendar": [], "deferred": []}

        accepted = list(fixed)
        calendar = [row.model_dump() | {"kind": "fixed"} for row in fixed]
        rejected, pending = [], []

        def flush():
            if pending:
                save(connection, run_id, claim, list(pending), clock)
                pending.clear()

        for index, row in enumerate(ordered(payload)):
            decision = stored.get(row.code)
            if decision is not None:
                # Saved adjudications are replayed, not recomputed.  Accepted
                # slots are re-booked so they still reject later requests.
                if decision["accepted"]:
                    assert book(connection, row), "saved acceptance no longer fits"
                    accepted.append(row)
                    calendar.append(row.model_dump() | {"kind": "observation"})
                else:
                    rejected.append((row, decision["blockers"]))
            else:
                inserted, blockers = accept(connection, row, accepted)
                if inserted:
                    calendar.append(row.model_dump() | {"kind": "observation"})
                else:
                    rejected.append((row, blockers))
                pending.append({
                    "code": row.code, "kind": "request", "accepted": inserted,
                    "blockers": blockers, "row_index": index,
                })
            if len(pending) >= ADJUDICATION_BATCH:
                flush()

        flush()
        # Renew after replaying too, and refuse if another claim took over.
        save(connection, run_id, claim, [], clock)

    return {
        "state": "ready_for_review", "fixed_conflicts": [], "calendar": calendar,
        # Deferred starts use the final accepted set, after the whole batch.
        "deferred": [{"code": row.code, "blockers": blockers, "next_start_min": next_start(row, accepted)}
                     for row, blockers in rejected],
    }
