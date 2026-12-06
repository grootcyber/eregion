"""CTL1 (#1516): the control set never falls back — its floor, held by the harness.

The control set (scripts/mutation_check.py, CONTROL) measures what the suite was never shaped to
find. Its floor lives in scripts/mutants/control.json: the mutants caught in every round of every
measure that raised it, their count, and the lowest budget of those measures. It only rises, by a
command (`python scripts/mutation_check.py --raise-control-floor DIR…`), never by a run alone.

A floor mutant that a measure at the floor's budget or above catches in no drawn round (SURVIVES,
FIXED-ONLY: the frozen sequences alone; STALE: its text left the code) is a fall back: red, in the
total of the release gate and of the night (`--total`), and in a run of its own (`--control`
without `--json`). Caught in some rounds only, it is said with the command that replays it: a
draw, not a fall back — the floor takes in only mutants caught in every round of each measure, so
one at the edge of the draw never enters it. Below the floor's budget, the floor is said, not held.

Every other control mutant is a survivor, with its reason written and reviewed by hand
(`survivors`), opening with its mark: DRAW (the draws reach it at times, measured), BLIND (the
machine does not play what it takes, or no property it checks tells the bug apart — the reason
says which), TO UNDERSTAND (nobody knows yet: named, never guessed). scripts/mutant_anchors.py
holds the file at each pull request. The standard library only: the gate's total runs it on a
runner where nothing is installed.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

MARKS = ("DRAW", "BLIND", "TO UNDERSTAND")
ROUNDS = re.compile(r"(\d+)/(\d+)")          # a row's detail: "1/2 (9s)", rounds caught of rounds
FILE = "scripts/mutants/control.json"


def _positive(value, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        raise ValueError(f"floor.{name}: a whole number, 1 or more ({value!r})")
    return value


def check(doc) -> dict:
    """The file's shape, or ValueError saying what is wrong."""
    try:
        floor, survivors = doc["floor"], doc["survivors"]
        ids = floor["mutants"]
        _positive(floor["examples"], "examples"), _positive(floor["rounds"], "rounds")
        caught = floor["caught"]
    except (KeyError, TypeError) as exc:
        raise ValueError(f"no {exc} where the floor's file wants it") from None
    if not isinstance(ids, list) or not all(isinstance(i, str) and i for i in ids):
        raise ValueError("floor.mutants: a list of mutant ids")
    if len(set(ids)) != len(ids):
        raise ValueError("floor.mutants: an id given twice")
    if caught != len(ids):
        raise ValueError(f"floor.caught says {caught!r}, its list holds {len(ids)}")
    if not isinstance(survivors, dict) or not all(isinstance(k, str) and isinstance(v, str) and v.strip()
                                                  for k, v in survivors.items()):
        raise ValueError("survivors: {id: its reason}, each reason written")
    return doc


def read(path: Path) -> dict:
    """The floor's file, read and checked: ValueError (OSError included) says why it cannot be."""
    try:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"{path}: unreadable ({type(exc).__name__})") from None
    except ValueError as exc:
        raise ValueError(f"{path}: no JSON ({exc})") from None
    return check(doc)


def mark(reason: str) -> str:
    """The mark a survivor's reason opens with (one of MARKS, then a colon), else ''."""
    word, colon, _ = reason.partition(":")
    return word if colon and word in MARKS else ""


def gone(doc: dict, control: set[str]) -> list[str]:
    """Each floor mutant this tree's control set no longer defines: a floor is lowered by no one —
    its mutant re-anchored when the code moves, never removed."""
    return [f"{m}: in the control floor ({FILE}), no control mutant of this tree: the floor never comes down"
            for m in sorted(set(doc["floor"]["mutants"]) - control)]


def faults(doc: dict, control: set[str]) -> list[str]:
    """What the file says wrong of this tree's control set: a floor mutant the tree lost (`gone`), a
    survivor without its reason, a reason for a floor mutant or for no mutant of the tree, a reason
    without its mark."""
    floor, reasons = set(doc["floor"]["mutants"]), doc["survivors"]
    out = gone(doc, control)
    out += [f"{m}: a control mutant out of the floor, without its reason ({FILE}, survivors)"
            for m in sorted(control - floor - set(reasons))]
    out += [f"{m}: in the control floor and given a reason as a survivor: take the reason off"
            for m in sorted(floor & set(reasons))]
    out += [f"{m}: a survivor's reason ({FILE}) for no control mutant of this tree"
            for m in sorted(set(reasons) - control - floor)]
    out += [f"{m}: its reason opens with no mark ({', '.join(MARKS)}, then a colon): {why[:60]!r}"
            for m, why in sorted(reasons.items()) if not mark(why)]
    return out


def held(doc: dict, examples: int, rounds: int) -> bool:
    """True when a measure at this budget holds the floor: at its sequences and rounds, or more."""
    return examples >= doc["floor"]["examples"] and rounds >= doc["floor"]["rounds"]


def caught_rounds(row) -> int:
    """The drawn rounds that caught this row's mutant: none for a STALE one, nor a detail unread."""
    if row[2] == "STALE":
        return 0
    m = ROUNDS.match(str(row[3]))
    return int(m.group(1)) if m else 0


def judge(doc: dict, rows: list) -> tuple[list, list]:
    """(each floor mutant measured and caught in no round — a fall back —, each caught in some rounds
    only — a draw, said). A HUNG one (MTO1) is neither: no verdict, red on its own in the harness."""
    floor = set(doc["floor"]["mutants"])
    measured = [r for r in rows if r[0] in floor and r[2] not in ("CAUGHT", "HUNG")]
    lost = [r for r in measured if caught_rounds(r) == 0]
    return lost, [r for r in measured if r not in lost]


def replay_of(mid: str, seed, examples: int, rounds: int) -> str:
    """The command that measures a control mutant again — on its shard's seed when it is known."""
    return (f"python scripts/mutation_check.py --control --only {mid}"
            + (f" --seed {seed}" if seed is not None else "") + f" --examples {examples} --rounds {rounds}")


def hold(doc: dict, rows: list, examples: int, rounds: int, seed_of: dict, say=print) -> list[str]:
    """The floor held on these rows (a run's, or a total's): each fall back said, and returned — the
    caller's red. Below the floor's budget, said, never held."""
    floor = doc["floor"]
    budget = f"{floor['examples']} sequences, {floor['rounds']} rounds"
    if not held(doc, examples, rounds):
        say(f"control floor: {floor['caught']} mutants at {budget} — not held at {examples} sequences, "
            f"{rounds} rounds: below the budget it was measured at, a draw tells nothing of it")
        return []
    lost, edge = judge(doc, rows)
    say(f"control floor: {floor['caught']} mutants at {budget}, held: "
        + (f"{len(lost)} fell back" if lost else "none fell back")
        + (f", {len(edge)} caught in some rounds only (a draw)" if edge else ""))
    for mid, title, verdict, detail in edge:
        say(f"  ~ {mid}  {verdict} {detail}: {title} — a floor mutant caught in some rounds only: a draw, "
            f"not a fall back; replay it: {replay_of(mid, seed_of.get(mid), examples, rounds)}")
    floor_seeds = floor.get("seeds", [])
    red = []
    for mid, title, verdict, detail in lost:
        red.append(f"{mid}: a control floor mutant caught in no round ({verdict} {detail}): {title}")
        say(f"  ✗ {mid}  {verdict} {detail}: {title} — in the control floor, caught in no round: the "
            f"control set fell back. Kill it again; replay: {replay_of(mid, seed_of.get(mid), examples, rounds)}")
        if floor_seeds:
            say(f"    floor replay: use --examples {floor['examples']} --rounds {floor['rounds']} "
                f"and try these floor seeds with --seed: {', '.join(map(str, floor_seeds))}")
    return red


def say_survivors(doc: dict, rows: list, say=print) -> None:
    """Each measured survivor with its reason; each caught in every round outside the floor, said:
    the floor may rise (--raise-control-floor), by a command, once the measures agree."""
    floor, reasons = set(doc["floor"]["mutants"]), doc["survivors"]
    out = [r for r in rows if r[0] not in floor]
    for mid, _title, verdict, detail in sorted(r for r in out if r[2] != "CAUGHT"):
        say(f"  · {mid}  {verdict} {detail}: {reasons.get(mid, 'NO REASON WRITTEN (scripts/mutant_anchors.py)')}")
    up = sorted(r[0] for r in out if r[2] == "CAUGHT")
    if up:
        say(f"  ↑ caught in every round, outside the floor: {', '.join(up)} — the floor rises by "
            f"--raise-control-floor, on the gate's and the nights' measures, never by itself")


def raised(doc: dict, measures: list) -> tuple[dict | None, list[str]]:
    """The file with its floor raised by `measures` — [(examples, rounds, rows, seeds)], each a whole
    measure of the control set: the floor before, and each mutant caught in every round of every
    measure; its budget the lowest of them all; the reasons of the mutants it takes in removed.
    (None, why) for a measure below the current budget, one that lost a floor mutant, or one where a
    mutant HUNG (MTO1): no verdict, so no proof the floor still holds — never risen over."""
    old = doc["floor"]
    problems = []
    for examples, rounds, rows, _seeds in measures:
        if not held(doc, examples, rounds):
            problems.append(f"measure at {examples} sequences, {rounds} rounds is below the control floor "
                            f"budget of {old['examples']} sequences, {old['rounds']} rounds")
            continue
        for mid, title, verdict, detail in judge(doc, rows)[0]:
            problems.append(f"{mid}: a floor mutant caught in no round ({verdict} {detail}) at {examples} "
                            f"sequences — the floor rises over no fall back: {title}")
        for mid, title, verdict, detail in rows:
            if verdict == "HUNG":
                problems.append(f"{mid}: HUNG at {examples} sequences ({detail}) — no verdict, the floor "
                                f"rises over none: {title}")
    if problems or not measures:
        return None, problems or ["no measure of the control set given"]
    every = set.intersection(*({r[0] for r in rows if r[2] == "CAUGHT"} for _e, _r, rows, _s in measures))
    ids = sorted(set(old["mutants"]) | every, key=_order)
    budgets = [(e, r) for e, r, _rows, _s in measures] + ([(old["examples"], old["rounds"])] if old["mutants"] else [])
    seeds = set(old.get("seeds", [])) | {s for *_x, given in measures for s in given if s is not None}
    floor = {"examples": min(e for e, _r in budgets), "rounds": min(r for _e, r in budgets),
             "caught": len(ids), "mutants": ids, "seeds": sorted(seeds)}
    survivors = {k: v for k, v in doc["survivors"].items() if k not in set(ids)}
    return {**doc, "floor": floor, "survivors": survivors}, []


def _order(mid: str):
    """C01 … C16, then M630 …: by letter, then by number."""
    return mid[:1], int(mid[1:]) if mid[1:].isdigit() else 0, mid


def write(doc: dict, path: Path) -> None:
    Path(path).write_text(json.dumps(check(doc), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
