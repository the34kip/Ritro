"""Social helpers over the Ritro launcher API (friends, chat, presence, party)."""
from __future__ import annotations

from typing import Any

from .api import ApiClient
from .models import ChatMsg, SocialState, SocialUser


def fetch_state(api: ApiClient) -> SocialState:
    return api.social_state()


def add_friend(api: ApiClient, code: str) -> tuple[str, SocialUser]:
    v = api.friend_add(code)
    return str(v.get("status") or ""), SocialUser.from_json(v.get("user") or {})


def respond_friend(api: ApiClient, user_id: int, accept: bool) -> None:
    api.friend_respond(user_id, accept)


def remove_friend(api: ApiClient, user_id: int) -> None:
    api.friend_remove(user_id)


def set_presence(api: ApiClient, status: str, game_title: str = "", appid: int = 0, slug: str = "") -> None:
    api.set_presence(status, game_title, appid, slug)


def lan_report(api: ApiClient, network_id: str, cidr: str, broadcast: str) -> None:
    api.lan_report(network_id, cidr, broadcast)


def chat_history(api: ApiClient, user_id: int, after_id: int = 0) -> list[ChatMsg]:
    return [ChatMsg.from_json(x) for x in api.chat_history(user_id, after_id)]


def chat_send(api: ApiClient, user_id: int, body: str) -> dict[str, Any]:
    return api.chat_send(user_id, body)


def send_invite(api: ApiClient, to_user_id: int, title: str = "", appid: int = 0, listing_id: int = 0) -> tuple[int, str]:
    v = api.send_invite(to_user_id, title, appid, listing_id)
    return int(v.get("invite_id") or 0), str(v.get("room_code") or "")


def respond_invite(api: ApiClient, invite_id: int, accept: bool) -> dict[str, Any]:
    return api.respond_invite(invite_id, accept)


def voice_ws_url(api: ApiClient, room: str) -> str:
    return api.voice_ws_url(room)


def party_members(v: dict[str, Any]) -> list[SocialUser]:
    return [SocialUser.from_json(x) for x in (v.get("members") or []) if isinstance(x, dict)]


def party_network(v: dict[str, Any]) -> str:
    return str(v.get("network_id") or "")


def party_broadcast(v: dict[str, Any]) -> str:
    return str(v.get("broadcast") or "")
