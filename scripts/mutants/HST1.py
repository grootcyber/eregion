"""HST1 (#1631): the history of the configuration turned between two writers loses no generation. Another writer
may turn history.jsonl between a writer's opening and its lock; the writer then held history.1.jsonl, saw it full
and renamed the new journal over it. M9895 takes the comparison of the file held to the one `path` names away
(the generation lost again); M9896 takes it away after the reopening that follows a rotation (a line written
into history.1, turned out at the next rotation; since HST2, `read` reads both generations). Measured by
tests/unit/test_config_queue.py -k hst1."""
HISTORY = "glorfindel/config_history.py"

MUTANTS = [
    ("M9895", "the file locked is never compared to the one history.jsonl names: a rotation between the opening "
     "and the lock renames the new journal over the generation held, lost (HST1)", HISTORY,
     "            if _same_file(fd, path):\n                return fd\n",
     "            if True:\n                return fd\n"),
    ("M9896", "the journal begun again after a rotation is locked unchecked: turned meanwhile by others, the line "
     "goes into history.1, out of the journal that is (HST1)", HISTORY,
     "            fd = _open_locked(path)                        # checked again",
     "            fd = os.open(path, _APPEND, 0o644); __import__(\"fcntl\").flock(fd, 2)  # checked again"),
]
TESTS = {
    "M9895": "tests/unit/test_config_queue.py -k hst1",
    "M9896": "tests/unit/test_config_queue.py -k hst1",
}
