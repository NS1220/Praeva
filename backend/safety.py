"""Rule-based emergency detection. Runs independently of any LLM."""
import re

EMERGENCY_PATTERNS = [
    r"chest (pain|pressure|tightness)", r"can'?t breathe|difficulty breathing|short(ness)? of breath",
    r"face droop|slurred speech|sudden (weakness|numbness)|worst headache",
    r"suicid|kill myself|end my life|self[- ]harm", r"unconscious|seizure|fainted",
    r"severe bleeding|vomiting blood|coughing (up )?blood", r"anaphyla|throat (swelling|closing)",
    r"sudden (vision loss|confusion)", r"stiff neck.*fever|fever.*stiff neck",
]
_RX = [re.compile(p, re.I) for p in EMERGENCY_PATTERNS]

def detect_emergency(text: str) -> list[str]:
    return [rx.pattern for rx in _RX if rx.search(text)]

EMERGENCY_MESSAGE = ("Some of the symptoms you described can indicate a medical emergency. "
                     "Contact your local emergency number or go to the nearest emergency department now. "
                     "This tool cannot assess emergencies.")

def minor_notice(age_group: str) -> str | None:
    if age_group == "under_18":
        return "This information is for a person under 18. Please involve a parent, guardian or doctor."
    return None
