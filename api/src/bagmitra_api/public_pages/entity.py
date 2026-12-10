"""The company that runs BaagMitra, as on its Certificate of Incorporation (owner 2026-12-10).

Only the legal name, the CIN and the registered address are published. PAN and TAN are not.
The address is copied exactly as the certificate prints it (owner 2026-12-10, Q166); do not
reword or "correct" it.
"""

from __future__ import annotations

LEGAL_NAME = "NORTHBOUND TECHNOLOGIES PRIVATE LIMITED"
CIN = "U62013ME2026PTC477968"
REGISTERED_ADDRESS = (
    "CO SHRI SHANKARRAO BHIMR, RAO GAIGOLE CHAKRADHAR NA, Paratwada, Paratwada, "
    "Amravati- 444805, Maharashtra"
)


def footer_line() -> str:
    """One line for every public page footer."""
    return f"{LEGAL_NAME} · CIN {CIN}"
