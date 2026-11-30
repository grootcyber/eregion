"""DOC9 (#1166): the bound of the model's spending said right — on Eregion's side, the watch's breaker is its only
bound, unless the operator sets a limit at the provider's; Eregion requires none. The provider caps at the
organisation's tier, or lower where the operator set a limit, recommended against abuse, never required.
M7482–M7491, measured by tests/unit/test_model_budget.py."""
MB = "glorfindel/model_budget.py"
OPS = "docs/operations.md"
_T = "tests/unit/test_model_budget.py"

MUTANTS = [
    ("M7482", "the watch's start line says the hard ceiling is at the provider's again: a limit supposed set (DOC9)",
     MB,
     '''                    f"({self.campaign_usd:.2f} $ par campagne) — côté Eregion, ce compte est la seule borne de "
                    "cette watch ; le fournisseur plafonne au palier de l'organisation, ou plus bas si l'opérateur "
                    "y a posé une limite (recommandé)"
''',
     '''                    f"({self.campaign_usd:.2f} $ par campagne) — le plafond dur est chez le fournisseur"
'''),
    ("M7483", "a count lost says the hard ceiling still holds at the provider's: a limit supposed set (DOC9; "
     "on the card in English since PRT3b)", MB,
     '''        return (f"The model budget's count, on {day} (UTC): {why}. {said} Beyond it, at the provider's, only "
                "the organisation's tier cap holds the watch, or a lower limit if the operator set one "
                "(recommended).")
''',
     '''        return (f"The model budget's count, on {day} (UTC): {why}. {said} The hard ceiling stays at the "
                "provider's.")
'''),
    ("M7484", "a count lost says the breaker still holds what it no longer counts (DOC9; PRT3b: what the journal "
     "does not hold)", MB,
     '''                "What the journal does not hold is not counted: a watch or a planner on another host, or whose "
                "journal is elsewhere.")
''',
     '''                "Everything spent today is counted.")
'''),
    ("M7485", "the alert's last step says the hard ceiling is at the provider's again (DOC9)", MB,
     '''    "Côté Eregion, ce disjoncteur est la seule borne de la watch ; le fournisseur plafonne au palier de "
    "l'organisation, ou plus bas si l'opérateur a posé une limite sur l'espace de travail de la clé — "
    "recommandé, contre une clé qui fuit (docs/operations.md, « Le budget du modèle »).",
''',
     '''    "Le plafond dur reste chez le fournisseur : la limite de dépense mensuelle de l'espace de travail de la clé.",
'''),
    ("M7486", "a limit the operator set (a 400 « API usage limits ») not read as the provider's: a failed cycle "
     "(DOC9)", MB,
     '"credit balance", "usage limit", "spend limit")', '"credit balance", "spend limit")'),
    ("M7487", "a 429 read only by its words or LiteLLM's class name: one whose message names no limit is a "
     "failed cycle — the reading by the status lost (DOC9)", MB,
     '    if getattr(exc, "status_code", None) == 429 or type(exc).__name__ == "RateLimitError":\n',
     '    if type(exc).__name__ == "RateLimitError":\n'),
    ("M7488", "the docs make the limit at the provider's a step of the install again (DOC9)", OPS,
     "**Une limite chez le fournisseur : recommandée, jamais obligatoire.**",
     "**Le plafond dur est chez le fournisseur : geste de l'opérateur, une fois.**"),
    ("M7489", "the docs forget that a second watch is outside the breaker (DOC9)", OPS,
     '''- une seconde watch : chaque watch a son propre compte ; deux watches sur le même hôte qui partagent le
  journal se comptent l'une l'autre (PRT3b), mais pas les parts des décisions en cours de l'autre (ses
  appels au prix inconnu, 0,15 $ ou plus chacune : trois tirages, et les tours de son enquête) ; sur deux
  hôtes, ou deux journaux, elles dépensent chacune tout leur budget ;
''', ""),
    ("M7490", "only the organisation's « specified API usage limit » read: a limit set on a workspace (« specified "
     "workspace API usage limits ») is a failed cycle (DOC9)", MB,
     '"credit balance", "usage limit", "spend limit")', '"credit balance", "specified api usage limit", "spend limit")'),
    ("M7491", "the docs no longer say a count and its journal deleted together start from 0 (DOC9; PRT3b: one "
     "of them lost, the day rebuilt)", OPS,
     "- le compte et son journal effacés ensemble : la journée repart à 0, comme un premier démarrage ; la\n",
     "- un fichier effacé, aussi : la ligne de démarrage le dit\n"),
]
TESTS = {f"M{n}": _T for n in range(7482, 7492)}
