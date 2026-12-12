# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""One place that decides what counts as text a person typed.

Three things kept getting through field-by-field checks, because ``min_length=1`` counts
characters rather than anything a person can see:

* A memory of only spaces was saved as an empty memory, and a project named only
  zero-width spaces showed up as a blank card. Both are "not empty" by length.
* A NUL in the middle of a name (``a\\0b``) was stored and then displayed as "AB", and a
  lone surrogate (``"\\ud800"``) could not be encoded on the way to SQLite, so the request
  ended in a 500 rather than a 422.
* Right-to-left override characters (U+202A to U+202E, U+2066 to U+2069) were accepted in
  names and titles, where they silently reverse the text around them. That is how a file
  called ``gpj.exe`` is made to read as ``exe.jpg``.

So this is deliberately one shared rule rather than a validator per field.
"""

from __future__ import annotations

import unicodedata
from typing import Annotated

from pydantic import BeforeValidator

BIDI_CONTROLS = frozenset("‪‫‬‭‮⁦⁧⁨⁩")
"""Embedding, override and isolate characters, which re-order the text around them."""

_INVISIBLE_CATEGORIES = frozenset({"Cc", "Cf", "Cs", "Zs", "Zl", "Zp"})
"""Control, format, surrogate and separator: nothing here puts a mark on the screen."""


def has_visible_characters(value: str) -> bool:
    """Whether anything in ``value`` would actually appear to a reader."""
    return any(unicodedata.category(char) not in _INVISIBLE_CATEGORIES for char in value)


def clean_text(value: str, *, multiline: bool = True) -> str:
    """Normalise text a person typed, or raise ``ValueError`` if there is none.

    Pydantic turns the ``ValueError`` into a 422 with the message attached, which is what
    the caller needs to see; left alone these values reached SQLite and became a 500 or,
    worse, a row nobody can read.
    """
    try:
        value.encode("utf-8")
    except UnicodeEncodeError as error:
        # A lone surrogate. Valid in a JSON string and in a Python str, but not encodable,
        # so it fails at the database rather than at the door unless we catch it here.
        raise ValueError("Text contains characters that are not valid Unicode.") from error

    value = unicodedata.normalize("NFC", value)
    value = value.replace("\r\n", "\n").replace("\r", "\n")
    if not multiline:
        # Turned into spaces rather than dropped: a name pasted from two lines should
        # read "one two", not "onetwo".
        value = value.replace("\n", " ").replace("\t", " ")
    keep = {"\n", "\t"} if multiline else set()
    value = "".join(
        char
        for char in value
        if char not in BIDI_CONTROLS and (char in keep or unicodedata.category(char) != "Cc")
    )
    if not multiline:
        value = " ".join(value.split())
    value = value.strip()

    if not has_visible_characters(value):
        raise ValueError("Text must contain at least one visible character.")
    return value


def _clean(value: object) -> object:
    return clean_text(value) if isinstance(value, str) else value


def _clean_line(value: object) -> object:
    return clean_text(value, multiline=False) if isinstance(value, str) else value


def _clean_line_or_empty(value: object) -> object:
    """For fields whose documented way of saying "nothing" is the empty string."""
    if not isinstance(value, str):
        return value
    return "" if not value.strip() else clean_text(value, multiline=False)


CleanText = Annotated[str, BeforeValidator(_clean)]
"""Body text: newlines and tabs survive, nothing invisible-only gets through."""

CleanLine = Annotated[str, BeforeValidator(_clean_line)]
"""A name or title: one line, inner whitespace collapsed.

For a field that may be omitted, write ``CleanLine | None``: the rule runs only when a
string is actually given, so leaving it out stays allowed and sending blank does not.
"""

CleanLineOrEmpty = Annotated[str, BeforeValidator(_clean_line_or_empty)]
"""A name or title where blank is a real value meaning "not set"."""
