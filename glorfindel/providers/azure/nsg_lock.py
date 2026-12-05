"""One NSG's lock at a time around a free priority chosen on it (ISO17, R-A13): its rules read, the priority
chosen, the pair written — never two writers between the read and the write. Two VMs behind one subnet's NSG
isolated at the same moment both read it, took the same first free priority, and Azure refused the second write
(`SecurityRuleConflict`): an isolation failed, said by an escalation.

The order is the one of `glorfindel.response.locks._nsg_lock`: the VM's lock first (the connector's, around the
whole write), then one NSG's, let go before another is taken.
"""
from __future__ import annotations

from glorfindel.response.locks import _nsg_lock, writer_wait_s


class OneNsgAtATime:
    """The lock of one NSG, held by one write of one VM; taking another lets the first go before.

    `take(rg, name)` waits `writer_wait_s()` at most, then raises TimeoutError naming the NSG — before anything is
    written on it. `release()` lets go of the one held (none: nothing); `with OneNsgAtATime() as held:` lets go at
    its end, whatever ends it."""

    def __init__(self):
        self._key: str | None = None
        self._lock = None

    def take(self, rg: str, name: str) -> None:
        key = f"{rg}/{name}".lower()
        if self._key == key:
            return
        self.release()
        lock = _nsg_lock(f"{rg}/{name}", timeout=writer_wait_s())
        try:
            lock.__enter__()
        except TimeoutError as exc:
            raise TimeoutError(
                f"NSG {rg}/{name} busy: another isolation or block is choosing a priority on it, waited "
                f"{writer_wait_s():.0f} s — nothing written on it, retry") from exc
        self._key, self._lock = key, lock

    def release(self) -> None:
        lock, self._key, self._lock = self._lock, None, None
        if lock is not None:
            lock.__exit__(None, None, None)

    def __enter__(self) -> "OneNsgAtATime":
        return self

    def __exit__(self, *exc) -> None:
        self.release()


def holding_one_nsg(method):
    """`method` given `held`, an OneNsgAtATime let go at its end whatever ends it (a write that raises)."""
    import functools

    @functools.wraps(method)
    def wrapper(self, *args, **kwargs):
        with OneNsgAtATime() as held:
            return method(self, *args, held=held, **kwargs)
    return wrapper


def plan_holding(held: OneNsgAtATime, plan_at, first: tuple[str, str], alt: dict | None, try_alt, take_alt,
                 seen: dict | None = None) -> tuple[dict, dict | None]:
    """The plan of a NIC's pair, made under the lock of the NSG it will be written on: `plan_at(rg, name, on_alt)`
    on the first NSG; when `try_alt(plan)` and the NIC has another one (`alt`), on that one, its own lock taken
    after the first's is let go; `take_alt(plan, alt_plan)` keeps it. Otherwise back to the first, read again
    under its lock — what was read before it was let go may have moved since.

    Returns (the plan to write, the first NSG's plan when the other one holds it, else None). `seen`: each NSG's
    rules as its plan read them (`existing`), noted."""
    def at(rg: str, name: str, on_alt: bool) -> dict:
        held.take(rg, name)
        plan = plan_at(rg, name, on_alt)
        if seen is not None:
            seen[(rg, name)] = plan["existing"]
        return plan

    plan = at(*first, False)
    if not (alt and try_alt(plan)):
        return plan, None
    alt_plan = at(alt["nsg_rg"], alt["nsg_name"], True)
    if take_alt(plan, alt_plan):
        return alt_plan, plan
    return at(*first, False), None
