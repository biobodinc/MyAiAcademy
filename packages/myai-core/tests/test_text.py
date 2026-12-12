# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Biobodinc. Part of MyAI Academy.
"""Text that is not really text must be refused, not stored.

Every case here was accepted before: a memory of only spaces became an empty memory, a
project named only zero-width spaces became a blank card, a NUL in the middle of a name
was stored and displayed as if it were not there, a lone surrogate crashed the request
with a 500, and bidi overrides silently reversed whatever was shown next to them.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from myai_core.text import BIDI_CONTROLS, clean_text, has_visible_characters


class TestCleanText:
    @pytest.mark.parametrize(
        "value",
        [
            "   \n\t ",  # bug 23: whitespace only
            "​​",  # bug 24: zero-width spaces only
            "‮‭",  # bug 25: nothing but overrides
            "\x00",
            "",
        ],
    )
    def test_text_with_nothing_visible_in_it_is_refused(self, value: str) -> None:
        with pytest.raises(ValueError, match="visible character"):
            clean_text(value)

    def test_a_lone_surrogate_is_refused_rather_than_left_to_the_database(self) -> None:
        with pytest.raises(ValueError, match="not valid Unicode"):
            clean_text("\ud800")

    def test_a_nul_in_the_middle_is_removed_not_kept(self) -> None:
        assert clean_text("a\x00b") == "ab"

    def test_overrides_are_stripped_but_the_words_around_them_survive(self) -> None:
        for control in BIDI_CONTROLS:
            assert clean_text(f"holiday{control}gpj.exe") == "holidaygpj.exe"

    def test_ordinary_text_is_left_alone(self) -> None:
        assert clean_text("Learn Welsh") == "Learn Welsh"
        assert clean_text("  padded  ") == "padded"

    def test_body_text_keeps_its_shape_and_a_name_does_not(self) -> None:
        assert clean_text("one\ntwo\tthree") == "one\ntwo\tthree"
        assert clean_text("one\ntwo\tthree", multiline=False) == "one two three"

    def test_accents_are_normalised_so_the_same_name_is_one_name(self) -> None:
        composed, decomposed = "Café", "Café"
        assert composed != decomposed
        assert clean_text(composed) == clean_text(decomposed)

    def test_emoji_and_scripts_without_letters_still_count_as_visible(self) -> None:
        for value in ("🎉", "日本語", "...", "42"):
            assert has_visible_characters(value)
            assert clean_text(value) == value


class TestThroughTheApi:
    def test_a_memory_of_only_spaces_is_refused(self, client: TestClient) -> None:
        client.post("/api/profile", json={"name": "Nova"})
        response = client.post("/api/memory", json={"content": "   \n\t ", "category": "fact"})
        assert response.status_code == 422
        assert client.get("/api/memory").json() == []

    def test_a_project_named_with_invisible_characters_is_refused(self, client: TestClient) -> None:
        client.post("/api/profile", json={"name": "Nova"})
        assert client.post("/api/projects", json={"name": "​​"}).status_code == 422

    def test_a_nul_does_not_reach_a_stored_name(self, client: TestClient) -> None:
        client.post("/api/profile", json={"name": "Nova"})
        created = client.post("/api/projects", json={"name": "a\x00b"})
        assert created.status_code == 201, created.text
        assert created.json()["name"] == "ab"

    def test_a_lone_surrogate_is_a_422_not_a_500(self, client: TestClient) -> None:
        """Sent as the escape a client writes, not as the character.

        No HTTP library can encode a lone surrogate, which is why this only ever
        appeared server-side: the JSON parser produces it from the escape.
        """
        client.post("/api/profile", json={"name": "Nova"})
        response = client.post(
            "/api/projects",
            content=rb'{"name":"\ud800"}',
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 422, f"got {response.status_code}: {response.text}"

    def test_an_ai_name_cannot_carry_a_right_to_left_override(self, client: TestClient) -> None:
        created = client.post("/api/profile", json={"name": "No‮va"})
        assert created.status_code in (200, 201), created.text
        assert created.json()["name"] == "Nova"
