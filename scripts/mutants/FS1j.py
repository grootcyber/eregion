"""FS1j (#1793): what the watch loads, neither the console nor the bot writes; a state absent closes the refusal
(docs/design/file-actions-signee.md §16). Each mutant takes a piece back:

- the restore by the CLI: M1954 a ~/.glorfindel absent lets it run in a container of the console or the bot (the mount
  missing, the CLI restores on Azure and writes its job where the watch never reads); M1955 absent, refused on the
  operator's workstation too (no hand named: the CLI makes it); M1956 the console's container names no hand (its
  mount missing, the refusal open again);
- the embedding model's cache: M1957 the bot mounts ~/.cache/chroma again, in writing (it chooses what the watch
  embeds); M1958 the console mounts it read-only (a mount it never needs: the watch's alone).
M1954–M1958."""
_RO = "tests/unit/test_state_read_only.py::"
_PR = "tests/unit/test_profiles.py::"

MUTANTS = [
    ("M1954", "a ~/.glorfindel absent lets the restore by the CLI run in the console's or the bot's container (FS1j)",
     "eregion_core/restore_queue.py",
     "        if hand not in runs_layout.HANDS:\n            return \"\"\n",
     "        return \"\"\n"),
    ("M1955", "a ~/.glorfindel absent refuses the restore by the CLI on the operator's workstation too (FS1j)",
     "eregion_core/restore_queue.py",
     "        if hand not in runs_layout.HANDS:\n",
     "        if False:\n"),
    ("M1956", "the console's container names no hand: its state mount missing, the restore by the CLI runs (FS1j)",
     "docker-compose.yml",
     "      EREGION_RUNS_WRITER: console\n",
     ""),
    ("M1957", "the bot mounts the embedding model's cache again, in writing (FS1j)", "docker-compose.yml",
     "      - ${HOME}/.glorfindel/injectors:/root/.glorfindel/injectors:ro\n      # FS1b : sa clé de la file d'actions",
     "      - ${HOME}/.glorfindel/injectors:/root/.glorfindel/injectors:ro\n"
     "      - ${HOME}/.cache/chroma:/root/.cache/chroma\n      # FS1b : sa clé de la file d'actions"),
    ("M1958", "the console mounts the embedding model's cache read-only, a mount it never needs (FS1j)",
     "docker-compose.yml",
     "      - ${HOME}/.glorfindel/injectors:/root/.glorfindel/injectors:ro\n      # Optional: mount glorfindel-config.yaml",
     "      - ${HOME}/.glorfindel/injectors:/root/.glorfindel/injectors:ro\n"
     "      - ${HOME}/.cache/chroma:/root/.cache/chroma:ro\n      # Optional: mount glorfindel-config.yaml"),
]

TESTS = {
    "M1954": f"{_RO}test_a_hand_without_its_state_mount_refuses_the_restore_by_the_cli",
    "M1955": f"{_RO}test_the_operators_own_cli_restores_as_before",
    "M1956": f"{_PR}test_the_console_and_the_bot_name_their_hand",
    "M1957": f"{_PR}test_the_embedding_models_cache_is_mounted_by_the_watch_alone",
    "M1958": f"{_PR}test_the_embedding_models_cache_is_mounted_by_the_watch_alone",
}
