"""ATW1 (#1608): the file written beside host.env — by `make imladris-env-injector` (host_env.py `--add`) and by
`make imladris-console-rotate` — written whole or raised, never renamed cut short: a write(2) may take fewer
bytes than asked without an error. M9822–M9825, measured by tests/unit/test_glorfindel_host.py and
tests/unit/test_console_rotate.py (an os.write forced short)."""
HOST_ENV = "infra/glorfindel-host/host_env.py"
ROTATE = "scripts/console_rotate.py"
_H = "tests/unit/test_glorfindel_host.py"
_R = "tests/unit/test_console_rotate.py"

MUTANTS = [
    ("M9822", "--add writes host.env by one os.write: a write cut short by a disk nearly full renames a cut "
     "host.env over the one in place, the lines written by hand lost (ATW1)", HOST_ENV,
     "            write_all(fd, text.encode(\"utf-8\"))\n",
     "            os.write(fd, text.encode(\"utf-8\"))\n"),
    ("M9823", "the console's rotation writes host.env by one os.write: a write cut short renames a cut host.env "
     "over the one in place (ATW1)", ROTATE,
     "            he.write_all(fd, text.encode(\"utf-8\"))",
     "            os.write(fd, text.encode(\"utf-8\"))"),
    ("M9824", "a write that takes no byte ends the writing in silence: the cut temporary file is renamed over "
     "host.env despite the failure (ATW1)", HOST_ENV,
     "            raise OSError(errno.ENOSPC, f\"short write: {len(data) - len(view)} of {len(data)} bytes "
     "written\")\n",
     "            break\n"),
    ("M9825", "the shared writing takes one write(2) and no more: the rest of a write cut short is never "
     "written (ATW1)", HOST_ENV,
     "    while view:\n        n = os.write(fd, view)\n",
     "    if view:\n        n = os.write(fd, view)\n"),
]
TESTS = {
    "M9822": f"{_H}::test_add_writes_every_byte_through_short_writes",
    "M9823": f"{_R}::test_the_console_s_host_env_is_written_whole_through_short_writes",
    "M9824": " ".join([f"{_H}::test_a_short_write_never_leaves_host_env_cut_short",
                       f"{_R}::test_a_short_write_never_leaves_the_console_s_host_env_cut_short"]),
    "M9825": " ".join([f"{_H}::test_add_writes_every_byte_through_short_writes",
                       f"{_R}::test_the_console_s_host_env_is_written_whole_through_short_writes"]),
}
