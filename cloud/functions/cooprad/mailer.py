"""Sending email: Azure Communication Services in production, a list in tests."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class Mailer(Protocol):
    def send(self, to: str, subject: str, text: str, html: str) -> None: ...


@dataclass
class FakeMailer:
    sent: list[tuple[str, str, str, str]] = field(default_factory=list)

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        self.sent.append((to, subject, text, html))


class AcsMailer:  # pragma: no cover - needs Azure
    """Azure Communication Services Email, signed in with the Function App's managed identity."""

    def __init__(self, endpoint: str, sender: str) -> None:
        from azure.communication.email import EmailClient
        from azure.identity import DefaultAzureCredential

        self.client = EmailClient(endpoint, DefaultAzureCredential())
        self.sender = sender

    def send(self, to: str, subject: str, text: str, html: str) -> None:
        message = {
            "senderAddress": self.sender,
            "recipients": {"to": [{"address": to}]},
            "content": {"subject": subject, "plainText": text, "html": html},
        }
        self.client.begin_send(message).result()
