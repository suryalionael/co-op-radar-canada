"""Where subscriptions live: Azure Table Storage in production, a dict in tests.

One row per subscription. The row key is the subscription's secret token, which is also what the
confirm and unsubscribe links carry. Stored fields are the minimum the alerts need: the email,
the filters, a status and four timestamps. Unsubscribing deletes the row.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field, replace
from typing import Any, Literal, Protocol

from cooprad.alerts import Filters, filters_from_dict

Status = Literal["pending", "active"]
PARTITION = "sub"


@dataclass(frozen=True)
class Subscriber:
    token: str
    email: str
    filters: Filters
    status: Status
    created_at: dt.datetime
    confirm_sent_at: dt.datetime | None = None
    confirmed_at: dt.datetime | None = None
    last_sent_at: dt.datetime | None = None
    sent_through: dt.date | None = None  # the newest first-seen day already emailed

    def with_(self, **changes: Any) -> Subscriber:
        return replace(self, **changes)


class SubscriberStore(Protocol):
    def get(self, token: str) -> Subscriber | None: ...
    def by_email(self, email: str) -> list[Subscriber]: ...
    def put(self, sub: Subscriber) -> None: ...
    def delete(self, token: str) -> None: ...
    def all(self) -> list[Subscriber]: ...


@dataclass
class MemoryStore:
    rows: dict[str, Subscriber] = field(default_factory=dict)

    def get(self, token: str) -> Subscriber | None:
        return self.rows.get(token)

    def by_email(self, email: str) -> list[Subscriber]:
        return [s for s in self.rows.values() if s.email == email]

    def put(self, sub: Subscriber) -> None:
        self.rows[sub.token] = sub

    def delete(self, token: str) -> None:
        self.rows.pop(token, None)

    def all(self) -> list[Subscriber]:
        return list(self.rows.values())


def to_entity(sub: Subscriber) -> dict[str, Any]:
    return {
        "PartitionKey": PARTITION,
        "RowKey": sub.token,
        "email": sub.email,
        "filters": json.dumps(sub.filters.to_dict(), sort_keys=True),
        "status": sub.status,
        "created_at": sub.created_at,
        "confirm_sent_at": sub.confirm_sent_at,
        "confirmed_at": sub.confirmed_at,
        "last_sent_at": sub.last_sent_at,
        "sent_through": sub.sent_through.isoformat() if sub.sent_through else None,
    }


def from_entity(entity: dict[str, Any]) -> Subscriber:
    status = entity["status"]
    if status not in ("pending", "active"):
        raise ValueError(f"unknown status {status!r}")
    return Subscriber(
        token=entity["RowKey"],
        email=entity["email"],
        filters=filters_from_dict(json.loads(entity.get("filters") or "{}")),
        status=status,
        created_at=entity["created_at"],
        confirm_sent_at=entity.get("confirm_sent_at"),
        confirmed_at=entity.get("confirmed_at"),
        last_sent_at=entity.get("last_sent_at"),
        sent_through=dt.date.fromisoformat(entity["sent_through"]) if entity.get("sent_through") else None,
    )


class TableStore:  # pragma: no cover - needs Azure
    """The `subscribers` table, reached with the Function App's managed identity."""

    def __init__(self, account_url: str, table: str = "subscribers") -> None:
        from azure.data.tables import TableServiceClient
        from azure.identity import DefaultAzureCredential

        service = TableServiceClient(endpoint=account_url, credential=DefaultAzureCredential())
        self.table = service.create_table_if_not_exists(table)

    def get(self, token: str) -> Subscriber | None:
        from azure.core.exceptions import ResourceNotFoundError

        try:
            return from_entity(self.table.get_entity(PARTITION, token))
        except ResourceNotFoundError:
            return None

    def by_email(self, email: str) -> list[Subscriber]:
        rows = self.table.query_entities("PartitionKey eq @p and email eq @e", parameters={"p": PARTITION, "e": email})
        return [from_entity(r) for r in rows]

    def put(self, sub: Subscriber) -> None:
        self.table.upsert_entity(to_entity(sub))

    def delete(self, token: str) -> None:
        self.table.delete_entity(PARTITION, token)

    def all(self) -> list[Subscriber]:
        return [from_entity(r) for r in self.table.query_entities("PartitionKey eq @p", parameters={"p": PARTITION})]
