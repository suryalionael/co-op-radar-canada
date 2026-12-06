"""The alert flows end to end, in memory: subscribe, confirm, digest, unsubscribe."""

from __future__ import annotations

import datetime as dt
from typing import Any

from cooprad.alerts import Filters, Links
from cooprad.mailer import FakeMailer
from cooprad.service import MAX_SUBSCRIPTIONS_PER_EMAIL, confirm, send_digests, subscribe, unsubscribe
from cooprad.store import MemoryStore, from_entity, to_entity

LINKS = Links(site="https://radar.example", api="https://api.example/api")
T0 = dt.datetime(2026, 12, 6, 15, 0, tzinfo=dt.UTC)
BODY = {"email": "Student@Uni.ca", "filters": {"term": "Summer 2027"}, "consent": True}


def token_from(mailer: FakeMailer) -> str:
    text = mailer.sent[-1][2]
    return text.split("confirm?token=")[1].split()[0]


def test_subscribe_confirm_digest_unsubscribe() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    assert subscribe(store, mailer, BODY, LINKS, T0).status == 202
    assert [m[0] for m in mailer.sent] == ["student@uni.ca"]
    token = token_from(mailer)
    assert store.get(token) is not None and store.get(token).status == "pending"  # type: ignore[union-attr]

    seen: list[tuple[Filters, dt.date]] = []

    def fetch(f: Filters, since: dt.date) -> list[dict[str, Any]]:
        seen.append((f, since))
        return [
            {"id": "p1", "title": "Data Co-op", "employer": "Acme", "term": "Summer 2027", "duration_months": "4",
             "first_seen": T0.date().isoformat()}
        ]  # fmt: skip

    assert send_digests(store, mailer, fetch, LINKS, T0) == 0  # nothing before confirmation
    assert confirm(store, token, T0 + dt.timedelta(minutes=5))
    day2 = T0 + dt.timedelta(days=1)
    assert send_digests(store, mailer, fetch, LINKS, day2) == 1
    assert seen[-1] == (Filters(term="Summer 2027"), T0.date() - dt.timedelta(days=1))  # from the day before
    assert "1 new posting" in mailer.sent[-1][1]
    assert store.get(token).sent_through == T0.date()  # type: ignore[union-attr]

    assert unsubscribe(store, token) and store.get(token) is None  # deleted, not flagged
    assert not unsubscribe(store, token)
    assert send_digests(store, mailer, fetch, LINKS, day2 + dt.timedelta(days=1)) == 0


def test_no_email_without_consent_or_with_bad_input() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    assert subscribe(store, mailer, BODY | {"consent": False}, LINKS, T0).status == 400
    assert subscribe(store, mailer, BODY | {"email": "nope"}, LINKS, T0).status == 400
    assert subscribe(store, mailer, BODY | {"filters": {"province": "XX"}}, LINKS, T0).status == 400
    assert subscribe(store, mailer, "not json", LINKS, T0).status == 400
    assert mailer.sent == [] and store.rows == {}


def test_honeypot_looks_accepted_but_does_nothing() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    assert subscribe(store, mailer, BODY | {"website": "spam.example"}, LINKS, T0).status == 202
    assert mailer.sent == [] and store.rows == {}


def test_repeat_requests_resend_at_most_hourly_and_never_reveal_status() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    assert (
        subscribe(store, mailer, BODY, LINKS, T0 + dt.timedelta(minutes=10)).message == "Check your inbox to confirm."
    )
    assert len(mailer.sent) == 1  # no second email within the hour
    subscribe(store, mailer, BODY, LINKS, T0 + dt.timedelta(hours=2))
    assert len(mailer.sent) == 2 and len(store.rows) == 1  # resent, same subscription
    confirm(store, token_from(mailer), T0 + dt.timedelta(hours=2))
    out = subscribe(store, mailer, BODY, LINKS, T0 + dt.timedelta(hours=3))
    assert out.status == 202 and len(mailer.sent) == 2  # already active: same reply, no email


def test_expired_pending_requests_cannot_be_confirmed() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    token = token_from(mailer)
    assert not confirm(store, token, T0 + dt.timedelta(days=8))
    assert store.get(token) is None
    assert not confirm(store, "", T0) and not confirm(store, "unknown", T0)


def test_an_address_can_hold_only_a_few_alerts() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    for i in range(MAX_SUBSCRIPTIONS_PER_EMAIL):
        at = T0 + dt.timedelta(hours=i)  # spread out, under the global hourly cap
        assert subscribe(store, mailer, BODY | {"filters": {"months": i + 1}}, LINKS, at).status == 202
    before = len(mailer.sent)
    out = subscribe(store, mailer, BODY | {"filters": {"months": 12}}, LINKS, T0)
    assert out.status == 202 and len(mailer.sent) == before  # same reply as always, but nothing sent


def test_table_entities_round_trip() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    sub = store.all()[0]
    assert from_entity(to_entity(sub)) == sub


# --- review fixes ---------------------------------------------------------------------------------

from cooprad.service import CONFIRMATIONS_PER_HOUR, purge_expired  # noqa: E402
from cooprad.store import Subscriber  # noqa: E402

D = dt.date(2026, 12, 10)


def active(token: str, email: str, sent_through: dt.date) -> Subscriber:
    at = dt.datetime(2026, 12, 1, tzinfo=dt.UTC)
    return Subscriber(token=token, email=email, filters=Filters(), status="active", created_at=at,
                      confirmed_at=at, sent_through=sent_through)  # fmt: skip


def board(*first_seen: dt.date) -> Any:
    rows = [
        {"id": f"p{d.isoformat()}", "title": "Co-op", "employer": "Acme", "first_seen": d.isoformat()}
        for d in first_seen
    ]

    def fetch(f: Filters, since: dt.date) -> list[dict[str, Any]]:
        return [r for r in rows if dt.date.fromisoformat(r["first_seen"]) > since]

    return fetch


def test_a_late_daily_load_does_not_lose_that_days_postings() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    store.put(active("t1", "a@b.ca", D - dt.timedelta(days=2)))
    at_14 = dt.datetime(2026, 12, 10, 14, tzinfo=dt.UTC)
    # 14:00 on D, but D's data hasn't landed yet: only yesterday's postings exist
    send_digests(store, mailer, board(D - dt.timedelta(days=1)), LINKS, at_14)
    assert store.get("t1").sent_through == D - dt.timedelta(days=1)  # type: ignore[union-attr]
    # D's postings land late; the next day's digest still carries them
    send_digests(store, mailer, board(D - dt.timedelta(days=1), D), LINKS, at_14 + dt.timedelta(days=1))
    assert "pdate" not in mailer.sent[-1][2] and f"p{D.isoformat()}" in mailer.sent[-1][2]
    assert len(mailer.sent) == 2


class FlakyMailer(FakeMailer):
    def send(self, to: str, subject: str, text: str, html: str, unsubscribe_url: str | None = None) -> None:
        if to.startswith("bad"):
            raise RuntimeError("recipient rejected")
        super().send(to, subject, text, html, unsubscribe_url)


def test_one_failed_send_does_not_stop_the_others() -> None:
    store, mailer = MemoryStore(), FlakyMailer()
    store.put(active("t1", "bad@b.ca", D - dt.timedelta(days=2)))
    store.put(active("t2", "good@b.ca", D - dt.timedelta(days=2)))
    assert send_digests(store, mailer, board(D), LINKS, dt.datetime(2026, 12, 10, 14, tzinfo=dt.UTC)) == 1
    assert [m[0] for m in mailer.sent] == ["good@b.ca"]
    assert store.get("t1").sent_through == D - dt.timedelta(days=2)  # type: ignore[union-attr]  # retried later


def test_the_send_budget_spreads_digests_over_runs_and_never_repeats_a_day() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    for i in range(3):
        store.put(active(f"t{i}", f"s{i}@b.ca", D - dt.timedelta(days=2)))
    at = dt.datetime(2026, 12, 10, 14, tzinfo=dt.UTC)
    assert send_digests(store, mailer, board(D), LINKS, at, budget=2) == 2
    assert send_digests(store, mailer, board(D), LINKS, at + dt.timedelta(hours=1), budget=2) == 1
    assert send_digests(store, mailer, board(D), LINKS, at + dt.timedelta(hours=2), budget=2) == 0
    assert sorted(m[0] for m in mailer.sent) == ["s0@b.ca", "s1@b.ca", "s2@b.ca"]


def test_digests_carry_one_click_unsubscribe_headers() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    store.put(active("t1", "a@b.ca", D - dt.timedelta(days=2)))
    send_digests(store, mailer, board(D), LINKS, dt.datetime(2026, 12, 10, 14, tzinfo=dt.UTC))
    assert mailer.unsubscribe_urls[-1] == LINKS.unsubscribe("t1")


def test_confirmation_emails_have_a_global_hourly_cap() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    for i in range(CONFIRMATIONS_PER_HOUR):
        assert subscribe(store, mailer, BODY | {"email": f"s{i}@uni.ca"}, LINKS, T0).status == 202
    out = subscribe(store, mailer, BODY | {"email": "late@uni.ca"}, LINKS, T0 + dt.timedelta(minutes=5))
    assert out.status == 429 and len(mailer.sent) == CONFIRMATIONS_PER_HOUR
    assert not store.by_email("late@uni.ca")
    assert (
        subscribe(store, mailer, BODY | {"email": "late@uni.ca"}, LINKS, T0 + dt.timedelta(hours=1, minutes=1)).status
        == 202
    )


def test_a_failed_confirmation_send_leaves_nothing_behind() -> None:
    store, mailer = MemoryStore(), FlakyMailer()
    out = subscribe(store, mailer, BODY | {"email": "bad@uni.ca"}, LINKS, T0)
    assert out.status == 503 and store.rows == {}


def test_expired_unconfirmed_requests_are_purged() -> None:
    store, mailer = MemoryStore(), FakeMailer()
    subscribe(store, mailer, BODY, LINKS, T0)
    assert purge_expired(store, T0 + dt.timedelta(days=6)) == 0
    assert purge_expired(store, T0 + dt.timedelta(days=8)) == 1 and store.rows == {}
