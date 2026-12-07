"""IPZ1 (#1840): the judge of one host address refuses an IPv6 zone (`%<scope>`).

Python reads `2001:db8::7%eth0`, and `2001:db8::7%x] or dst any or dst [::1`, as ONE IPv6 address and writes
it back whole: `single_host_ip` returned it as it came — the judge of the approval (the console, the CLI's
`glorfindel block`) and of `blockable_ip`, the funnel of every block. A link-local address with a zone was
refused (link-local), a global one was not; `::ffff:a.b.c.d%x` lost its zone in the IPv4 it is judged as. An
address that carries a zone is now refused, on the entry, by the judge and so by each of its callers; an
address without one is judged as before (IPv4, IPv6, an IPv4 written as IPv6 returned as that IPv4, SEC2b).

The oracle: what the judge and its callers return or raise — never a mark of the code. Documentation
addresses only (RFC 3849, RFC 5737). No Azure, no model.
"""
from __future__ import annotations

import pytest

from glorfindel import approval, config, gestures
from glorfindel.response.policy import blockable_ip, single_host_ip

V6 = "2001:db8::7"                                  # documentation (RFC 3849)
V4 = "198.51.100.7"                                 # documentation (RFC 5737)
ZONED = [
    f"{V6}%eth0",                                   # a global address with a zone
    f"{V6}%1",                                      # a numeric zone
    "fe80::1%eth0",                                 # link-local with a zone (refused before, refused still)
    f"{V6}%x] or dst any or dst [::1",              # a hostile value after `%`: the cut's filter rewritten
    f"::ffff:{V4}%x",                               # an IPv4 written as IPv6, with a zone it would lose
    f"  {V6}%eth0  ",                               # spaces around, as the entry is stripped
]


@pytest.fixture(autouse=True)
def home(isolated_glorfindel_home, tmp_path, monkeypatch):
    """A config of nothing: the private ranges shipped."""
    path = tmp_path / "glorfindel-config.yaml"
    path.write_text("")
    monkeypatch.setattr(config, "_DEFAULT_PATHS", [path])


@pytest.mark.parametrize("ip", ZONED)
def test_an_address_with_a_zone_is_no_single_host(ip):
    """M3825, M3826, M3827, M3828."""
    with pytest.raises(ValueError, match="IPv6 zone"):
        single_host_ip(ip)


@pytest.mark.parametrize("ip", ZONED)
def test_blockable_ip_refuses_an_address_with_a_zone(ip):
    """The funnel of every block — the agent's, an approval's, the CLI's, a reassertion's, on every provider."""
    with pytest.raises(ValueError, match="IPv6 zone"):
        blockable_ip(ip)
    with pytest.raises(ValueError, match="IPv6 zone"):
        blockable_ip(ip, exposed=False)             # the AWS connector's


@pytest.mark.parametrize("ip", ZONED)
def test_the_approval_refuses_an_address_with_a_zone(ip):
    """The console's two guards (`gestures.address_refusal`) and the never-block one (`approval.address_refusal`):
    nothing returned, the reason said."""
    assert gestures.address_refusal(ip)[0] == ""
    assert "IPv6 zone" in gestures.address_refusal(ip)[1]
    assert approval.address_refusal(ip)[0] == ""
    assert "IPv6 zone" in approval.address_refusal(ip)[1]


def test_the_refusal_says_the_value_bounded():
    """The hostile value said as a quoted text, cut at 60 characters — never a line of its own."""
    ip = f"{V6}%" + "x" * 200 + "\nnext line"
    with pytest.raises(ValueError) as exc:
        single_host_ip(ip)
    said = str(exc.value)
    assert "\n" not in said and "x" * 61 not in said


@pytest.mark.parametrize("ip,judged", [
    (V4, V4),
    (V6, V6),
    ("2001:DB8:0::7", V6),
    (f"::ffff:{V4}", V4),                           # SEC2b: judged, and returned, as its IPv4
    (f"  {V6}  ", V6),
])
def test_an_address_without_a_zone_is_judged_as_before(ip, judged):
    assert single_host_ip(ip) == judged
    assert blockable_ip(ip) == judged
    assert gestures.address_refusal(ip) == (judged, "")
    assert approval.address_refusal(ip) == (judged, "")


@pytest.mark.parametrize("ip,said", [
    ("2001:db8::/64", "adresse IP invalide"),       # a range
    ("*", "adresse IP invalide"),
    ("Internet", "adresse IP invalide"),            # a tag
    ("198.51.100.7%eth0", "adresse IP invalide"),   # no IPv4 takes a zone: invalid, as before
    ("fe80::1", "non routable ou réservée"),
    ("::1", "non routable ou réservée"),
    ("::", "non routable ou réservée"),
    ("ff02::1", "non routable ou réservée"),
    ("::ffff:169.254.169.254", "non routable ou réservée"),
])
def test_the_other_refusals_stay_as_they_were(ip, said):
    with pytest.raises(ValueError, match=said):
        single_host_ip(ip)
