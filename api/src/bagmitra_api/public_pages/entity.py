"""The company that runs BaagMitra, as on its Certificate of Incorporation (owner 2026-12-10).

Only the legal name, the CIN and the registered-office place are published. PAN and TAN are not.
The certificate's street line is cut short by the registry, so only the town, district, PIN
and state are shown until the owner gives the full address (OPEN_QUESTIONS Q166).
"""

from __future__ import annotations

LEGAL_NAME = "NORTHBOUND TECHNOLOGIES PRIVATE LIMITED"
CIN = "U62013ME2026PTC477968"
REGISTERED_PLACE = {
    "mr": "परतवाडा, जि. अमरावती ४४४८०५, महाराष्ट्र",
    "en": "Paratwada, Amravati 444805, Maharashtra",
}


def footer_line() -> str:
    """One line for every public page footer."""
    return f"{LEGAL_NAME} · CIN {CIN}"
