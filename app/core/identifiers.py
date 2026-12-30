"""RFC and CURP checks: pure functions that name the problem and never repeat the value.

Patterns: SAT schema tdCFDI.xsd, types t_RFC and t_CURP, read on 2026-12-22 from
http://www.sat.gob.mx/sitio_internet/cfd/tipoDatos/tdCFDI/tdCFDI.xsd
They bound the month and the day separately, so an impossible date such as
February 30 matches. That is intended: synthetic identities must belong to nobody.
"""

import re
from enum import StrEnum

_DATE = r"[0-9]{2}(?:0[1-9]|1[012])(?:0[1-9]|[12][0-9]|3[01])"

_RFC = re.compile(rf"[A-Z&Ñ]{{3,4}}{_DATE}[A-Z0-9]{{2}}[0-9A]")

_CURP_STATE = r"(?:[ABCMTZ]S|[BCJMOT]C|[CNPST]L|[GNQ]T|[GQS]R|C[MH]|[MY]N|[DH]G|NE|VZ|DF|SP)"
_CURP = re.compile(
    rf"[A-Z][AEIOUX][A-Z]{{2}}{_DATE}[MHX]{_CURP_STATE}[BCDFGHJ-NP-TV-Z]{{3}}[0-9A-Z][0-9]"
)

# RFC check digit: the value of each character is its position in this string.
# Source: the SAT procedure released through INFOMEX, "Anexo 3", as transcribed in
# https://solucionfactible.com/sfic/capitulos/timbrado/rfc-digito-verificador.jsp
# The original document is no longer online. The same table and modulus are in
# python-stdnum (stdnum/mx/rfc.py) and phpcfdi/rfc (src/CheckSum.php).
_RFC_CHARACTERS = "0123456789ABCDEFGHIJKLMN&OPQRSTUVWXYZ Ñ"
_RFC_BODY_LENGTH = 12
_RFC_MODULUS = 11


class IdentifierProblem(StrEnum):
    """Why an identifier needs review."""

    RFC_FORMAT = "rfc_format"
    RFC_CHECK_DIGIT = "rfc_check_digit"
    CURP_FORMAT = "curp_format"


def rfc_check_digit(body: str) -> str:
    """Compute the check digit of an RFC given without its last character.

    A company RFC is one character shorter, so it is padded with a leading blank.
    """
    padded = body.rjust(_RFC_BODY_LENGTH)
    weights = range(_RFC_BODY_LENGTH + 1, 1, -1)
    total = sum(
        _RFC_CHARACTERS.index(character) * weight
        for character, weight in zip(padded, weights, strict=True)
    )
    # Remainder 0 gives "0" and remainder 1 gives 10, written "A".
    return _RFC_CHARACTERS[-total % _RFC_MODULUS]


def rfc_problem(rfc: str) -> IdentifierProblem | None:
    """Return why the RFC needs review, or None when it passes."""
    if _RFC.fullmatch(rfc) is None:
        return IdentifierProblem.RFC_FORMAT
    if rfc[-1] != rfc_check_digit(rfc[:-1]):
        return IdentifierProblem.RFC_CHECK_DIGIT
    return None


def curp_problem(curp: str) -> IdentifierProblem | None:
    """Return why the CURP needs review, or None when it passes.

    Format only: the last digit is not verified as a check digit.
    """
    return None if _CURP.fullmatch(curp) else IdentifierProblem.CURP_FORMAT
