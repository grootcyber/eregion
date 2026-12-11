"""The conclusion of a model's step-by-step reasoning, as the console's feed shows it — out of api.py (its
ceiling, WCH1; SEC-M r2)."""
import re


def extract_conclusion(text: str, max_chars: int = 120) -> str:
    """Extract the conclusion from a step-by-step LLM reasoning.

    The reasoning is typically structured as:
        Étape 1 – ... (preamble)
        Étape 2 – ... (analysis)
        Étape N – ... (conclusion / action decision)

    We take the LAST step chunk since it contains the decision rationale,
    not the first which is always the preamble.
    """
    clean = re.sub(r'\*\*(.*?)\*\*', r'\1', text)
    clean = re.sub(r'\*(.*?)\*', r'\1', clean)
    # Split on step markers (Étape N / Step N) — any variant
    parts = re.split(r'(?i)(?:étape|step)\s+\d+\s*[–\-:]', clean)
    # Take the last non-trivial chunk (usually the conclusion)
    chunk = next(
        (p.strip() for p in reversed(parts) if len(p.strip()) > 20),
        clean,
    )
    # First sentence of that chunk
    sentence = re.split(r'[.!?]\s+', chunk)[0] or chunk
    return sentence.strip()[:max_chars]
