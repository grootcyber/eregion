"""The dossier's reads of Log Analytics, in the catalogue's form (DOS5, #1309; `docs/design/dossier-isolation.md`
§3.2 F1e, §3.3 F2, §3.4 F3a and F3b, §3.5 F4a and F4b, §7; the catalogue's form: `glorfindel/enquiry/catalog.py`).

Five KQL reads, each a `catalog.Read`, each on the VM the registry names (`_ResourceId`, never the line's
`Computer`, SEC-I), each **on a window anchored on the signal's hour T** — written in the query as two
`datetime()` literals by the code (`{debut}`, `{fin}`), never an `ago()` read back from the moment the query
runs: read twenty minutes late, it still reads the minutes that mattered.
  perf_minute_series  the enquiry's own (ENQ5a, `catalog.READS`), coded once: the guest's disk writes by
                      minute and by volume, T − 5 min → T + 3 min, with how far the table has ingested (F2);
  perf_recurrence     the shipped rule's computation (`ransomware-disk-write`: a step of 25 s or less, the mean
                      of two consecutive samples of the same volume above 45 MB/s; a coarser step, one sample
                      above 25 MB/s) replayed over T − 10 days → T for this VM only (Q6): the hours where it
                      would have fired, by volume; the same hour as T, day after day; the window really
                      covered (the workspace's retention may be shorter) (F3a);
  backup_writes       the guest's highest write in the minutes from each start of a `Backup` job of the vault
                      (DOS4's `backup_jobs`, the platform's word) to five minutes after it, over the same ten
                      days (F3b) — the starts written in the query as `datetime()` literals by the code, from
                      the times the vault gave, never a text of the line;
  guest_context       what the guest says it does around T, T − 30 min → T + 10 min: the lines of the Azure
                      agent, of cron, of the package updates, and the facilities read in the window — a family
                      not seen is not collected or wrote nothing, never « no update » (F1e);
  ssh_logins          sshd's own lines over T − 10 days → T: the `Accepted` lines of the last 24 h (the filters
                      of `successful_auth_from_ip`, without its address), the failures of the last 24 h and of
                      the ten days (the filters of `ssh-brute-force`) — counts, accounts and addresses bounded,
                      the rest counted (F4a, F4b).

**The values**: the VM's id through its check (`catalog.PARAMS["vm"]`, `kql.resource_id`), then a KQL string
literal (`kql.literal`, SEC4c); the window's bounds, T − 24 h, the hour of T and the vault's starts are
`datetime()` and integer literals the code writes from times it parsed — never a text as it was given.

**Their authors**: `Perf` is the guest's, provocable (a local user makes a real write, every night at the
same hour if he likes, to train the series); `Syslog` is the guest's, **forgeable** (any local process writes
there, under the tag it likes). The vault's starts are the platform's.

**Apart from `READS`** (Q8, 23/11), as DOS4's: none is measured at the bench yet (DH8, DH9; F1e's families) —
only the dossier reads them, for the human; `perf_minute_series` is the catalogue's, served at the harness.
No new right: the Log Analytics Reader Imladris holds (§6).
"""
from __future__ import annotations

from datetime import timedelta
from types import MappingProxyType
from typing import Mapping

from glorfindel.enquiry import catalog
from glorfindel.enquiry.catalog import (
    GUEST_FORGEABLE, GUEST_PROVOCABLE, LINUX, PERF_LATENCY_S, READS_HERE, SYSLOG_LATENCY_S, WINDOWS, Read,
)
from glorfindel.enquiry.platform import JOBS_LATENCY_S

RECURRENCE_DAYS = 10          # Q6 (12/11): N
LOGIN_HOURS = 24              # F4a: the `Accepted` lines of the last day
BACKUP_AFTER_MIN = 5          # F3b: the minutes after a job's start
STARTS_MAX = 40               # F3b: the jobs' starts crossed at most (F1a keeps the last 40)
LISTED = 10                   # values listed by a fact, the rest counted
# Who writes what: Perf can be provoked by a local user, Syslog forged (catalog.py, §4.1).
PERF_AUTHOR = GUEST_PROVOCABLE
SYSLOG_AUTHOR = GUEST_FORGEABLE
_NO_SYSLOG = "Syslog : une VM Windows n'y écrit pas (le journal d'événements, non lu par le dossier)"

PERF_RECURRENCE = """
let debut = {debut};
let fin = {fin};
let ecritures = Perf
| where TimeGenerated between (debut .. fin)
| where _ResourceId =~ {vm}
| where ObjectName in ("Logical Disk", "LogicalDisk")
| where CounterName == "Disk Write Bytes/sec"
| project TimeGenerated, InstanceName, CounterValue
| order by InstanceName asc, TimeGenerated asc
| extend Same = prev(InstanceName) == InstanceName
| extend Gap = iff(Same, TimeGenerated - prev(TimeGenerated), timespan(null)),
         PrevValue = iff(Same, prev(CounterValue), real(null));
let jugees = ecritures
| join kind=leftouter (ecritures | summarize Step = minif(Gap, Gap >= 1s) by InstanceName) on InstanceName
| extend Fine = isnotnull(Step) and Step <= 25s
| extend Rate = iff(Fine, iff(Gap <= 25s, (CounterValue + PrevValue) / 2, real(null)), CounterValue)
| extend Pic = (Fine and Rate > 45000000) or (not(Fine) and Rate > 25000000);
let pics = jugees
| summarize Fenetres = countif(Pic), MaxMBs = round(max(Rate) / 1000000, 1), PasS = toint(any(Step) / 1s)
    by Heure = bin(TimeGenerated, 1h), InstanceName
| where Fenetres > 0
| top 200 by Heure desc
| extend Part = "pic";
let nuits = jugees
| where hourofday(TimeGenerated) == {heure}
| summarize Fenetres = countif(Pic), MaxMBs = round(max(Rate) / 1000000, 1)
    by Heure = bin(TimeGenerated, 1d), InstanceName
| extend Part = "meme_heure";
let couverture = ecritures
| summarize Premier = min(TimeGenerated), Dernier = max(TimeGenerated), Echantillons = count()
| extend Part = "couverture";
union pics, nuits, couverture
"""

BACKUP_WRITES = """
let debut = {debut};
let fin = {fin};
let departs = datatable(Depart: datetime) [{departs}];
let minutes = Perf
| where TimeGenerated between (debut .. fin)
| where _ResourceId =~ {vm}
| where ObjectName in ("Logical Disk", "LogicalDisk")
| where CounterName == "Disk Write Bytes/sec"
| summarize MaxW = max(CounterValue), Nombre = count() by Minute = bin(TimeGenerated, 1m), InstanceName;
departs
| extend Minute = range(bin(Depart, 1m), Depart + {apres}, 1m)
| mv-expand Minute to typeof(datetime)
| join kind=inner (minutes) on Minute
| summarize MaxMBs = round(max(MaxW) / 1000000, 1), Echantillons = sum(Nombre) by Depart, InstanceName
| order by Depart asc, InstanceName asc
| limit 400
"""

GUEST_CONTEXT = """
let debut = {debut};
let fin = {fin};
let journal = Syslog
| where TimeGenerated between (debut .. fin)
| where _ResourceId =~ {vm};
let familles = journal
| extend Famille = case(ProcessName in~ ("waagent", "WALinuxAgent"), "agent",
                         ProcessName in~ ("CRON", "cron", "crond", "anacron"), "cron",
                         ProcessName in~ ("apt", "apt-get", "apt.systemd.daily", "unattended-upgrade",
                                          "unattended-upgrades", "dpkg"), "mises_a_jour",
                         "")
| where isnotempty(Famille)
| summarize Lignes = count(), Premiere = min(TimeGenerated), Derniere = max(TimeGenerated),
            Exemples = make_list(substring(SyslogMessage, 0, 160), 3) by Famille;
let facilites = journal
| summarize Facilites = make_set(Facility, 20), Total = count();
union familles, facilites
"""

# sshd's own lines (SEC2): its tag, and its wording at the start of the line — never a user name holding it.
SSH_LOGINS = """
let debut = {debut};
let fin = {fin};
let jour = {jour};
Syslog
| where TimeGenerated between (debut .. fin)
| where _ResourceId =~ {vm}
| where ProcessName in ("sshd", "sshd-session")
| extend Accepte = Facility == "auth" and SyslogMessage startswith "Accepted ",
         Echec = Facility == "auth" and (SyslogMessage has "Failed password" or SyslogMessage has "Invalid user")
| where Accepte or Echec
| extend Recent = TimeGenerated >= jour,
         Compte = extract(@"^Accepted \\S+ for (\\S+) from ", 1, SyslogMessage),
         Adresse = iff(Accepte, extract(@"^Accepted \\S+ for \\S+ from (\\S+) port \\d+", 1, SyslogMessage),
                       extract(@"from ([0-9.]+) port \\d+( ssh2)?( \\[preauth\\])?\\]?\\s*$", 1, SyslogMessage))
| summarize Acceptees = countif(Accepte and Recent), SourcesAcceptees = dcountif(Adresse, Accepte and Recent),
            Comptes = make_set_if(Compte, Accepte and Recent, 10),
            AdressesAcceptees = make_set_if(Adresse, Accepte and Recent, 10),
            PremiereAcceptee = minif(TimeGenerated, Accepte and Recent),
            DerniereAcceptee = maxif(TimeGenerated, Accepte and Recent),
            Echecs24h = countif(Echec and Recent), Sources24h = dcountif(Adresse, Echec and Recent),
            EchecsNj = countif(Echec), SourcesNj = dcountif(Adresse, Echec)
"""
MARKS = ("debut", "fin", "vm", "heure", "departs", "apres", "jour")    # the code writes them, never the model

_SYSLOG = MappingProxyType({LINUX: READS_HERE, WINDOWS: _NO_SYSLOG})
_BOTH = MappingProxyType({LINUX: READS_HERE, WINDOWS: READS_HERE})

GUEST_READS: Mapping[str, Read] = MappingProxyType({r.id: r for r in (
    catalog.READS["perf_minute_series"],
    Read("perf_recurrence",
         "Les fenêtres où la règle d'écriture disque aurait tiré sur cette VM, par heure et par volume, sur les dix "
         "jours avant le signal ; la même heure que le signal, jour après jour.",
         PERF_RECURRENCE, ("vm",), timedelta(days=RECURRENCE_DAYS), PERF_LATENCY_S, PERF_AUTHOR, _BOTH),
    Read("backup_writes",
         "L'écriture disque la plus haute de la VM dans les cinq minutes qui suivent chaque départ d'un job de "
         "sauvegarde du coffre, sur les dix jours avant le signal.",
         BACKUP_WRITES, ("vm",), timedelta(days=RECURRENCE_DAYS), max(PERF_LATENCY_S, JOBS_LATENCY_S), PERF_AUTHOR,
         _BOTH,
         ahead=timedelta(minutes=10)),
    Read("guest_context",
         "Ce que l'invité dit faire autour du signal (l'agent Azure, cron, les mises à jour de paquets), et les "
         "facilités de Syslog lues dans la fenêtre.",
         GUEST_CONTEXT, ("vm",), timedelta(minutes=30), SYSLOG_LATENCY_S, SYSLOG_AUTHOR, _SYSLOG,
         ahead=timedelta(minutes=10)),
    Read("ssh_logins",
         "Les lignes de sshd de la VM : les connexions acceptées des dernières 24 heures, les échecs des 24 heures "
         "et des dix jours, avant le signal.",
         SSH_LOGINS, ("vm",), timedelta(days=RECURRENCE_DAYS), SYSLOG_LATENCY_S, SYSLOG_AUTHOR, _SYSLOG),
)})
