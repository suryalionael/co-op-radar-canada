"""Links in emails show a button; only the button changes anything."""

from __future__ import annotations

from cooprad.pages import action_page, valid_token

TOKEN = "A" * 43


def test_page_posts_the_token_back() -> None:
    page = action_page("unsubscribe", TOKEN, "https://api.example/api/", "https://radar.example")
    assert '<form method="post" action="https://api.example/api/unsubscribe">' in page
    assert f'name="token" value="{TOKEN}"' in page and "Unsubscribe</button>" in page


def test_odd_tokens_get_no_form_and_are_never_echoed() -> None:
    for bad in ("", "short", '"><script>alert(1)</script>' + "x" * 30, "a b" * 20):
        page = action_page("confirm", bad, "https://api.example/api", "https://radar.example")
        assert "<form" not in page and "<script>alert" not in page
    assert valid_token(TOKEN) and not valid_token("x" * 19)
