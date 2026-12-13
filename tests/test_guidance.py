"""Health guidance exists for every category x group x language, plus helpers."""

from __future__ import annotations

import pytest

from saans_api.agent.tools import best_window, detect_language
from saans_api.alerts.push import generate_vapid_keys
from saans_api.alerts.tokens import InvalidTokenError, make_token, read_token
from saans_api.guidance import (
    DISCLAIMER,
    GUIDANCE,
    Group,
    category_from_label,
    guidance_with_disclaimer,
)
from saans_core.settings import Settings
from saans_ml.aqi import Category


@pytest.mark.parametrize("language", ["en", "ur"])
@pytest.mark.parametrize("category", list(Category))
@pytest.mark.parametrize("group", list(Group))
def test_every_combination_has_text(language: str, category: Category, group: Group) -> None:
    text = GUIDANCE[language][category][group]  # type: ignore[index]
    assert len(text) > 20
    full = guidance_with_disclaimer(category, group, language)  # type: ignore[arg-type]
    assert full.endswith(DISCLAIMER[language])


def test_urdu_text_is_in_urdu_script() -> None:
    text = GUIDANCE["ur"][Category.UNHEALTHY][Group.GENERAL]
    assert any("؀" <= ch <= "ۿ" for ch in text)


def test_worse_categories_are_stricter() -> None:
    assert "avoid all" in GUIDANCE["en"][Category.HAZARDOUS][Group.GENERAL].lower()
    assert "enjoy" in GUIDANCE["en"][Category.GOOD][Group.GENERAL].lower()


@pytest.mark.parametrize(
    ("label", "expected"),
    [
        ("Unhealthy", Category.UNHEALTHY),
        ("very_unhealthy", Category.VERY_UNHEALTHY),
        ("USG", Category.USG),
        ("Unhealthy for Sensitive Groups", Category.USG),
    ],
)
def test_category_labels(label: str, expected: Category) -> None:
    assert category_from_label(label) is expected


def test_unknown_category() -> None:
    with pytest.raises(ValueError):
        category_from_label("smoky")


def test_best_window_prefers_cleanest_hours() -> None:
    hours = [{"pm25": v} for v in (200, 180, 90, 80, 85, 220)]
    start, length = best_window(hours)
    assert (start, length) == (2, 3)


def test_tokens_round_trip_and_reject_tampering() -> None:
    s = Settings(_env_file=None)
    token = make_token(s, "confirm", 42)
    assert read_token(s, "confirm", token) == 42
    with pytest.raises(InvalidTokenError):
        read_token(s, "unsubscribe", token)  # different purpose
    with pytest.raises(InvalidTokenError):
        read_token(s, "confirm", token + "x")


def test_vapid_keys_have_browser_format() -> None:
    public, private = generate_vapid_keys()
    assert len(public) == 87  # 65 bytes, base64url without padding
    assert len(private) == 43


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("kal Lahore mein jogging kab karun?", "Roman Urdu"),
        ("Aaj shaam ki AQI kitni hogi?", "Roman Urdu"),
        ("Is it safe for my kids to play outside this evening?", "English"),
        ("لاہور میں آج ہوا کیسی ہے؟", "Urdu (Nastaliq script)"),
    ],
)
def test_detect_language(text: str, expected: str) -> None:
    assert detect_language(text) == expected
