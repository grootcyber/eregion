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
  - The dedicated subscription is enrolled in the Runs view as the watch reads it (STS1): a run confined to it no
    longer carries the NOT ENROLLED chip. The console now receives `EREGION_STRATUS_SUBSCRIPTION` and
    `EREGION_PROTECTED_SUBSCRIPTIONS`, the same variables as the watch (`docker-compose.yml`, no new `host.env`
    line), and calls the watch's own code (`board.dedicated_enrollment`: `engine_exercise.config()`, then
    `Enrollment`), only in a run confined to it (`confinement: stratus-subscription`), the same condition as its
    name: a window that names the dedicated subscription without that confinement is no exercise of the engine for
    the watch, and stays Not enrolled. A configuration unset, unreadable or refused (not a GUID, equal to
    `AZURE_SUBSCRIPTION_ID` or to a protected subscription) enrolls nothing: the chip stays, the safe side. A VM
    keeps its enrollment by tags. Neither id is ever shown, by the page, the API or a hover. On an Imladris that
    carries WSUB1's variables, recreate the console with the watch: `docker compose up -d watch war-room`
    (`docs/operations.md`, WSUB1's modop). A refused configuration writes « the Stratus engine's window marks
    nothing » in the console's log too, at the first read of `/api/exercises`.
  - Tests: `tests/unit/test_console_exercises.py`, `tests/unit/test_console_signed_detections.py`,
    `tests/unit/test_glorfindel_host.py`; mutants M2224 to M2229, M2248, M2249 and M2304
    (`scripts/mutants/STP3.py`).
