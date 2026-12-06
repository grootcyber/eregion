"""FS1h (#1768): the CD's refusal of a release whose signed action queue would refuse every gesture says the right
gesture first (the keys, their line in host.env, the push, then the retry), and « EREGION_ACTION_QUEUE=0 » after
it with its price — no gesture of the console nor the bot, the watch's CLI only, until the line is removed —, never
« for one release » (since FS1e, #1599, no direct call stays behind it). M558, M559, measured by
tests/unit/test_host_cd.py."""
CD = "infra/glorfindel-host/cd/eregion_cd.py"
_CD = "tests/unit/test_host_cd.py"
_TAIL = '            f"imladris-cd-retry. {QUEUE_OFF_PRICE}"\n'

MUTANTS = [
    ("M558", "the CD's refusal offers « 0 » again « for one release », without its price: an operator who follows it "
             "deploys a release where neither the console nor the bot acts, for as long as the line stays (FS1h)", CD,
     _TAIL, '            f"imladris-cd-retry — or EREGION_ACTION_QUEUE=0 in host.env, for one release"\n'),
    ("M559", "the CD's refusal names « 0 » before the gesture of the keys: the way that turns off every gesture read "
             "first (FS1h)", CD,
     '            f"{what}. The gesture: make imladris-queue-keys, its line in host.env, make imladris-push, then make "\n'
     + _TAIL,
     '            f"{what}. {QUEUE_OFF_PRICE}. The gesture: make imladris-queue-keys, its line in host.env, make "\n'
     '            f"imladris-push, then make imladris-cd-retry"\n'),
]
TESTS = {"M558": _CD, "M559": _CD}
