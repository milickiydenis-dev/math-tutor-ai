"""Replaceable text provider contract. No network provider is enabled."""

from typing import AsyncIterator, Literal, Protocol, TypedDict


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


class ChatProvider(Protocol):
    def stream(self,messages:list[Message],schema:dict) -> AsyncIterator[str]: ...

