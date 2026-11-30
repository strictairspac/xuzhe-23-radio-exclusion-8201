from sqlalchemy import select, update

from src.constants import LEASE_MS, Status
from src.models import decisions as decision_rows
from src.models import runs


class LeaseLost(RuntimeError):
    """The claim that produced this work no longer holds the run's lease."""


def load(connection, run_id: str):
    statement = select(decision_rows).where(decision_rows.c.run_id == run_id)
    rows = connection.execute(statement).mappings().all()
    return {row["code"]: dict(row) for row in rows}


def save(connection, run_id: str, claim: str, entries: list[dict], clock) -> None:
    """Commit decisions and renew the lease atomically, fenced on the claim.

    The run row is locked, so a competing claim either waits for this commit or
    has already replaced the claim; in the latter case nothing here is written.
    """
    now = clock()
    try:
        state = connection.execute(
            select(runs.c.status, runs.c.claim, runs.c.lease_at_ms)
            .where(runs.c.id == run_id).with_for_update()
        ).mappings().first()
        if (
            state is None or state["status"] != Status.RUNNING or state["claim"] != claim
            or state["lease_at_ms"] is None or state["lease_at_ms"] <= now
        ):
            raise LeaseLost(f"Run {run_id} no longer belongs to claim {claim}")
        for entry in entries:
            connection.execute(decision_rows.insert().values(
                run_id=run_id, claim=claim, created_at_ms=now, **entry,
            ))
        connection.execute(
            update(runs).where(runs.c.id == run_id).values(lease_at_ms=now + LEASE_MS)
        )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
