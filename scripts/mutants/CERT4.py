"""CERT4 (#1564; infra/glorfindel-host/README.md, « L'application de l'exécuteur de restore », step 3): the block that
draws the restore executor's key, after the last reviews of CERT3.

Two blocks pasted together (two terminals of the same operator, one HOME) would share their new names, and one could
publish the other's key or certificate. The block takes a lock first — `flock -n` on a descriptor opened in its
subshell, given back at any exit — before it touches a new name, and holds it to its final check. Measured by
tests/unit/test_restore_key_procedure.py, the block read from the README and played by bash and zsh, a fake openssl
that waits for the test's word on a fifo: M9458 drops the lock (the second block publishes its own key), M9459 takes
it after the cleaning (the first block's new names removed by the second), M9460 holds a lock only a success gives
back (a directory, removed before the ✓: after a failure or a ^C of the first block, the next one refused).

M9461 publishes cert.pem right after the concatenation, before its key is checked — the reviewer's mutant of CERT3's
fourth round, which no test took. Measured by the same file: a new PEM that a chmod does not set right, the former
certificate must stay."""
README = "infra/glorfindel-host/README.md"
_K = "tests/unit/test_restore_key_procedure.py"

_I = "         "                                      # the block's indentation in the README
_REFUSED = ("{ echo \"✗ un autre bloc tire déjà la clé dans $d (un autre terminal) : rien n'est touché ; le laisser "
            "finir\" >&2; exit 1; }\n")
_LOCK = f"{_I}exec 9<>key.lock\n{_I}flock -n 9 || " + _REFUSED
_CLEAN = f"{_I}rm -f -- key.pem key.pem.new cert.pem.new restore.pem.new\n"
_DRAW = (
    f"{_I}openssl req -x509 -newkey rsa:3072 -nodes -days 365 -subj \"/CN=eregion-restore-executor\" \\\n"
    f"{_I}  -keyout key.pem.new -out cert.pem.new\n"
)
_CAT = f"{_I}cat key.pem.new cert.pem.new > restore.pem.new\n"
_CHECKED = (
    f"{_I}rm -f -- key.pem.new\n"
    f"{_I}chmod 600 -- restore.pem.new\n"
    f"{_I}[ -f restore.pem.new ] && [ ! -L restore.pem.new ] && [ \"$(stat -c '%a %u' restore.pem.new)\" = "
    "\"600 $(id -u)\" ] \\\n"
    f"{_I}  || {{ echo \"✗ $d/restore.pem.new n'est pas un fichier ordinaire en 600 à $(id -un) : l'ancien "
    "restore.pem reste\" >&2; exit 1; }\n"
    f"{_I}command mv -T -- restore.pem.new restore.pem\n"
    f"{_I}[ ! -e restore.pem.new ] || {{ echo \"✗ $d/restore.pem.new n'a pas été renommé : l'ancien restore.pem "
    "reste\" >&2; exit 1; }\n"
)
_CERT = f"{_I}command mv -T -- cert.pem.new cert.pem\n"
_FINAL = (
    f"{_I}[ -f restore.pem ] && [ ! -L restore.pem ] && [ \"$(stat -c '%a %u' restore.pem)\" = \"600 $(id -u)\" ] "
    "\\\n"
    f"{_I}  || {{ echo \"✗ $d/restore.pem n'est pas un fichier ordinaire en 600 à $(id -un)\" >&2; exit 1; }}\n"
)
_DONE = f"{_I}echo \"✓ $d/restore.pem : un fichier ordinaire en 600, à $(id -un)\"\n"
_REST = _DRAW + _CAT + _CHECKED + _CERT + _FINAL

MUTANTS = [
    ("M9458", "the block that draws the restore key takes no lock: a second block pasted beside the first publishes "
              "its own key (CERT4)", README,
     _LOCK + _CLEAN,
     _CLEAN),
    ("M9459", "the block that draws the restore key takes its lock after the cleaning: a second block removes the "
              "first one's new names before it is refused (CERT4)", README,
     _LOCK + _CLEAN,
     _CLEAN + _LOCK),
    ("M9460", "the block that draws the restore key holds a lock that only a success gives back: after a failure "
              "or a ^C, the next block refused (CERT4)", README,
     _LOCK + _CLEAN + _REST + _DONE,
     f"{_I}mkdir key.lock.d 2>/dev/null || " + _REFUSED + _CLEAN + _REST + f"{_I}rmdir key.lock.d\n" + _DONE),
    ("M9461", "the block that draws the restore key publishes cert.pem before its key is checked (CERT4)", README,
     _CAT + _CHECKED + _CERT,
     _CAT + _CERT + _CHECKED),
]

TESTS = {
    "M9458": f"{_K}::test_a_second_block_touches_nothing_while_the_first_holds_the_lock",
    "M9459": f"{_K}::test_a_second_block_touches_nothing_while_the_first_holds_the_lock",
    "M9460": f"{_K}::test_the_lock_is_given_back_at_any_end_of_the_first_block",
    "M9461": f"{_K}::test_a_new_pem_not_private_never_replaces_the_former",
}
