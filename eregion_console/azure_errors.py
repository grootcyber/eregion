"""What the console says of an Azure refusal (FS1d, #1598): the 403 of an identity that only reads.

The console's identity only reads since FS1d: a write it still tries (its direct call, with
EREGION_ACTION_QUEUE=0) meets a 403, said here — never « grant it a write role ». Out of ``api.py``
(its ceiling, ``tests/unit/test_file_sizes.py``), which imports these under the same names."""
from __future__ import annotations

# The direct call (EREGION_ACTION_QUEUE=0) meets a 403: the queue, the way back.
_IAM_GAP_MSG = (
    "Permission denied (Azure 403) — the console's identity only reads since FS1d: never grant it a write "
    "role. The watch runs this action from the signed queue: turn it back on (EREGION_ACTION_QUEUE empty "
    "or 1, its default). See docs/operations.md, its section on the Azure identities."
)
# The queue on, a 403 met here is not the direct call's: never « turn it back on » — it is.
_IAM_GAP_QUEUED_MSG = (
    "Permission denied (Azure 403) — the console's identity only reads since FS1d: never grant it a write "
    "role. See docs/operations.md, its section on the Azure identities."
)


def _iam_gap_msg() -> str:
    """C6 (FS1d): what a 403 says — « turn the queue back on » only when it is off (EREGION_ACTION_QUEUE=0)."""
    from eregion_core.action_queue import enabled
    return _IAM_GAP_MSG if not enabled() else _IAM_GAP_QUEUED_MSG
