"""What the console's feed shows of a decision's words — out of api.py (its ceiling, WCH1; SEC-M r2).

Since RSN1 (#2185) the model gives a short justification, kept under the internal key `reasoning`; a cycle
written before holds a step-by-step text (« Étape N – … » / « Step N: … »). Both are read here."""
import re

_STEP = re.compile(r'(?i)(?:étape|step)\s+\d+\s*[–\-:]')
JUSTIFICATION_MAX = 1000      # 2 to 4 sentences asked; past it, it is no short justification


def extract_conclusion(text: str, max_chars: int = 120) -> str:
    """A short justification, whole; of a former step-by-step text, its conclusion.

    The step-by-step text was typically structured as:
        Étape 1 – ... (preamble)
        Étape 2 – ... (analysis)
        Étape N – ... (conclusion / action decision)

    Of it, the LAST step chunk is taken since it contains the decision rationale, not the first which
    is always the preamble — its first sentence, within `max_chars`, as of any text too long to be a
    justification. One step named inside a justification does not make it a step-by-step text.
    """
    clean = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    clean = re.sub(r'\*(.*?)\*', r'\1', clean).strip()
    parts = _STEP.split(clean)
    stepped = len(parts) > 2 or _STEP.match(clean) is not None
    if not stepped and len(clean) <= JUSTIFICATION_MAX:
        return clean
    # Take the last non-trivial chunk (usually the conclusion)
    chunk = next(
        (p.strip() for p in reversed(parts) if len(p.strip()) > 20),
        clean,
    )
    # First sentence of that chunk
    sentence = re.split(r'[.!?]\s+', chunk)[0] or chunk
    return sentence.strip()[:max_chars]
