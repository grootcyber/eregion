### Fixed
- **The Runs view names a detection on a run's dedicated subscription as Stop all does, never by its id** (STP3,
  #2060; `docs/dagorlad.md`, `docs/design/console.md`). « read the return channel » listed each detection by the last
  segment of its resource: on a run confined to its dedicated subscription (STS1), the subscription's GUID. The API
  (`GET /api/channel/detections/<run>`) now gives each detection `resource_name`, from `board.detection_target`:
  `dedicated subscription` when the detection is on the window's target that Stop all names so (case and a final
  slash aside), else its own last segment. Only a target of the run's window is ever named the subscription: a
  detection on another subscription, or with no window read for the run, keeps its id. The detection the watch
  signed is returned untouched. A name missing, empty or not a string (a host from before) falls back to the last
  segment, as before.
  - A target's last segment is now read past a final slash in the Runs view, as the server reads it: a VM written
    `/…/vm-a/` is said `vm-a`, with its full id on hover (before: an empty name, and `vm-a` on hover).
  - Tests: `tests/unit/test_console_exercises.py`, `tests/unit/test_console_signed_detections.py`; mutants M2224 to
    M2229 (`scripts/mutants/STP3.py`).
