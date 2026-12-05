"""ATW2 (#1624): the pair rotation, the history of the configuration and the journal of the perimeter pairs write
every byte or say it — `os.write` may take fewer bytes than it was given (a full disk, a signal) without raising.
M9838–M9841 put back the single `os.write` of each of the four writers: a cut .envrc renamed over the whole one,
a cut copy kept, a history line cut in silence, a note of a pair lost without its warning. Measured by
tests/unit/test_pair_rotate.py, tests/unit/test_config_queue.py and tests/unit/test_reassert.py.
M9848–M9850 (the review r1): the watch's own history line swallowed again, a pair written unnoted forgotten by
`pair_written_since`, a line raised left in the history (no truncation)."""
ROTATE = "scripts/pair_rotate.py"
_T = "tests/unit/test_pair_rotate.py"

MUTANTS = [
    ("M9838", "write_atomic writes .envrc in one os.write: a short write renamed over .envrc, half of it "
     "installed in silence (ATW2)", ROTATE,
     '            os.fchmod(fd, mode)\n            bs.write_all(fd, text.encode("utf-8"))\n',
     '            os.fchmod(fd, mode)\n            os.write(fd, text.encode("utf-8"))\n'),
    ("M9839", "keep_copy writes the copy of .envrc in one os.write: a cut copy kept, the one .envrc would be "
     "put back from (ATW2)", ROTATE,
     '            bs.write_all(fd, text.encode("utf-8"))\n            os.fsync(fd)\n        finally:\n'
     '            os.close(fd)\n    except BaseException:\n        copy.unlink',
     '            os.write(fd, text.encode("utf-8"))\n            os.fsync(fd)\n        finally:\n'
     '            os.close(fd)\n    except BaseException:\n        copy.unlink'),
    ("M9840", "a history line of the configuration written in one os.write: cut by a full disk in silence, "
     "the change never said unnoted (ATW2)", "glorfindel/config_history.py",
     "        _write_all(fd, data)\n",
     "        os.write(fd, data)\n"),
    ("M9841", "a note of a perimeter pair written in one os.write: cut by a full disk, lost without the "
     "« written unnoted » warning (ATW2)", "glorfindel/response/pair_journal.py",
     "            _write_all(fd, line.encode())\n",
     "            os.write(fd, line.encode())\n"),
    ("M9848", "the watch's own history line ('first', 'lost') cut by a full disk swallowed in silence again "
     "(ATW2, r1)", "glorfindel/config_applied.py",
     "    except OSError as exc:\n        say(f\"configuration: the history could not be written, its line '{kind}' lost \"\n",
     "    except OSError as exc:\n        return\n        say(f\"configuration: the history could not be written, its line '{kind}' lost \"\n"),
    ("M9849", "a pair written unnoted forgotten by pair_written_since: an acknowledged card's pair written, its "
     "note cut, then gone — unsaid, a card less (ATW2, r1)", "glorfindel/response/pair_journal.py",
     "    if _unnoted_since(_pair_journal(), pairs, floor):\n        return True\n",
     "    if False:\n        return True\n"),
    ("M9850", "a history line raised but left in the file: the next line's break makes a confirmation said "
     "unwritten readable (ATW2, r1)", "glorfindel/config_history.py",
     "                os.ftruncate(fd, size)\n",
     "                pass\n"),
]
TESTS = {
    "M9838": f"{_T}::test_atw2_a_short_write_never_renames_a_cut_envrc "
             f"{_T}::test_atw2_a_short_write_during_the_rotation_leaves_everything_as_it_was "
             f"{_T}::test_atw2_a_short_put_back_keeps_the_copy_and_never_a_cut_envrc",
    "M9839": f"{_T}::test_atw2_a_short_copy_of_envrc_raises_and_is_removed "
             f"{_T}::test_atw2_a_short_write_during_the_rotation_leaves_everything_as_it_was",
    "M9840": "tests/unit/test_config_queue.py -k atw2",
    "M9841": "tests/unit/test_reassert.py -k atw2",
    "M9848": "tests/unit/test_config_queue.py -k atw2_the_watchs_own",
    "M9849": "tests/unit/test_reassert.py -k atw2",
    "M9850": "tests/unit/test_config_queue.py -k atw2",
}
