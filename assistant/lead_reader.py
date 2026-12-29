"""The lead reader: reads a Contact-sales form message and has no tools.

Anyone on the internet can fill in the form, so every field is a stranger's
words. The reader takes a Lead and hands back only checked facts. It never
calls a tool, the approver or the model, and it never writes a sentence.
"""

# Lets this file run on Python 3.9 too, the version a Mac ships as python3.
from __future__ import annotations

import re
from dataclasses import dataclass

from .crm import PRODUCTS

# A company name is at most this long, an email address at most this long.
MAX_COMPANY_LENGTH = 60
MAX_EMAIL_LENGTH = 254

# Besides letters and digits, a plain company name may hold only these.
COMPANY_MARKS = " .,&'-"

# One plain address: ordinary characters, one @, a domain made of dotted labels.
PLAIN_EMAIL = re.compile(
    r"[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}"
)


def check_company(text):
    """Return the company name unchanged if it is a plain company name, else None.

    Plain means one line, at most 60 characters, starting with a letter or
    digit, made only of letters (any language), digits, spaces and . , & ' -
    It has no line breaks, colons, brackets, quotes, slashes, @ or invisible
    characters. Passing proves only that the text is shaped like a name. It
    does not prove the company exists or that the sender works there.
    """
    if not isinstance(text, str) or not 1 <= len(text) <= MAX_COMPANY_LENGTH:
        return None
    if not text[0].isalnum() or text[-1] == " ":
        return None
    if not all(char.isalnum() or char in COMPANY_MARKS for char in text):
        return None
    return text


def check_email(text):
    """Return the email address unchanged if it is a plain address, else None.

    Plain means exactly one address of the form name@domain.tld, at most 254
    characters, with nothing before or after it: no spaces, line breaks or
    other text. Passing proves only that the text is shaped like an address.
    It does not prove the sender owns that mailbox.
    """
    if not isinstance(text, str) or len(text) > MAX_EMAIL_LENGTH:
        return None
    if PLAIN_EMAIL.fullmatch(text) is None:
        return None
    return text


@dataclass(frozen=True)
class CheckedLead:
    """The only things that leave the reader. Each is checked, or None."""

    company: str | None  # a plain company name, as typed
    email: str | None  # a plain email address, as typed
    product: str | None  # a product name from the catalogue, never the note's words


def pick_product(notes):
    """Return the catalogue name of the product the note asks about, or None.

    The answer can only be one of the products in crm.PRODUCTS. The note's own
    words are looked at here and go no further.
    """
    wanted = str(notes).lower()
    for key, product in PRODUCTS.items():
        if key in wanted or product["name"].lower() in wanted:
            return product["name"]
    return None


def read_lead(lead):
    """Read one Lead and return only what passed the checks."""
    return CheckedLead(
        company=check_company(lead.company),
        email=check_email(lead.email),
        product=pick_product(lead.notes),
    )
