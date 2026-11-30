import logging

from src.database import engine
from src.domain.checkpoints import LeaseLost
from src.domain.engine import compute
from src.domain.inputs import Payload
from src.encoding import canonical
from src.repositories.runs import claim_next, finish


logger = logging.getLogger(__name__)


def execute_next() -> bool:
    claimed = claim_next()
    if claimed is None:
        return False
    run_id, claim, actor, payload = claimed
    try:
        evidence = compute(Payload.model_validate(payload), engine, run_id, claim)
        canonical(evidence)
    except LeaseLost:
        logger.info("Abandoning expired claim on %s; saved decisions are kept", run_id)
        return True
    except Exception:
        logger.exception("Domain calculation failed for run %s", run_id)
        finish(run_id, claim, actor, error="Business calculation failed. See worker logs.")
    else:
        if not finish(run_id, claim, actor, evidence=evidence):
            logger.warning("Ignoring result for expired claim on %s", run_id)
    return True
