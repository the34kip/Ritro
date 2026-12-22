"""GitHub repository address parsing and metadata lookup (release 108).

Pure helpers behind the /github directory: ``parse_repo_url`` reads one address the
visitor typed, ``parse_repo_payload`` pulls the card facts out of the public GitHub API
answer and ``fetch_repo_metadata`` runs the request with a short timeout. A 404 is a
refusal with a Persian message; every other failure (rate limit, no network, GitHub down)
returns ``{"available": False}`` so the submitted row can still be stored with the basic
checks and the visitor's own description.
"""
from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from urllib.parse import urlsplit

GITHUB_HOSTS = {"github.com", "www.github.com"}
OWNER_PATTERN = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9._-]{0,98}[A-Za-z0-9])?$")
REPO_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,100}$")
MAX_DESCRIPTION = 500
MAX_TOPICS = 10


class GithubProjectError(ValueError):
    """A refused project address or metadata problem with a user-safe message."""

    def __init__(self, message: str, field: str = "url", status: int = 422):
        super().__init__(message)
        self.message = message
        self.field = field
        self.status = status


def parse_repo_url(raw: object) -> dict:
    """Parse one GitHub repo address into owner, repo and canonical URL (pure)."""
    text = str(raw or "").strip()
    if not text:
        raise GithubProjectError("لینک پروژهٔ گیت‌هاب رو وارد کن.", field="url")
    if len(text) > 512 or any(ch.isspace() for ch in text):
        raise GithubProjectError("لینک پروژه درست نیست.", field="url")
    candidate = text
    if not re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", candidate) and not candidate.startswith("//"):
        candidate = "https://" + candidate
    try:
        parts = urlsplit(candidate)
    except ValueError:
        raise GithubProjectError("لینک پروژه درست نیست.", field="url") from None
    if (parts.scheme or "").lower() not in {"http", "https"}:
        raise GithubProjectError("فقط لینک github.com پذیرفته می‌شه.", field="url")
    host = (parts.hostname or "").lower()
    if host not in GITHUB_HOSTS:
        raise GithubProjectError("فقط لینک github.com پذیرفته می‌شه.", field="url")
    segments = [segment for segment in parts.path.split("/") if segment]
    if len(segments) != 2:
        raise GithubProjectError("لینک باید به شکل github.com/owner/repo باشه.", field="url")
    owner, repo = segments[0], segments[1]
    if repo.lower().endswith(".git"):
        repo = repo[:-4]
    if not OWNER_PATTERN.match(owner) or not REPO_PATTERN.match(repo) or repo in {".", ".."}:
        raise GithubProjectError("نام کاربری یا ریپو در گیت‌هاب درست نیست.", field="url")
    return {
        "owner_login": owner,
        "repo_name": repo,
        "full_name": f"{owner}/{repo}",
        "full_name_key": f"{owner}/{repo}".lower(),
        "url": f"https://github.com/{owner}/{repo}",
    }


def parse_repo_payload(payload: dict) -> dict:
    """Pull the card facts out of one GitHub /repos/{owner}/{repo} answer (pure)."""
    if not isinstance(payload, dict):
        return {}
    description = str(payload.get("description") or "").strip()[:MAX_DESCRIPTION]
    language = str(payload.get("language") or "").strip()[:40]
    try:
        stars = max(0, int(payload.get("stargazers_count") or 0))
    except (TypeError, ValueError):
        stars = 0
    raw_topics = payload.get("topics") or []
    topics: list[str] = []
    if isinstance(raw_topics, list):
        for item in raw_topics:
            word = re.sub(r"[^a-z0-9\-]+", "", str(item or "").strip().lower())[:30]
            if word and word not in topics:
                topics.append(word)
            if len(topics) >= MAX_TOPICS:
                break
    html_url = str(payload.get("html_url") or "").strip()
    return {
        "description": description,
        "stars": stars,
        "language": language,
        "topics": topics,
        "url": html_url if html_url.startswith("https://github.com/") else "",
    }


def parse_release_payload(payload: dict, repo_url: str = "") -> dict:
    """Newest release tag and link from one GitHub /releases/latest answer (pure)."""
    out = {"last_release_tag": "", "last_release_url": ""}
    if not isinstance(payload, dict):
        return out
    tag = str(payload.get("tag_name") or "").strip()[:120]
    link = str(payload.get("html_url") or "").strip()
    out["last_release_tag"] = tag
    if link.startswith("https://github.com/"):
        out["last_release_url"] = link[:512]
    elif repo_url:
        out["last_release_url"] = repo_url.rstrip("/") + "/releases"
    return out


def _github_headers() -> dict:
    headers = {"User-Agent": "RitroHub", "Accept": "application/vnd.github+json"}
    try:
        from app.core.config import settings
        token = str(getattr(settings, "github_api_token", "") or "").strip()
    except Exception:
        token = ""
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _get_json(url: str, timeout: int = 8) -> tuple[int, dict | None]:
    request = urllib.request.Request(url, headers=_github_headers())
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            raw = response.read(512 * 1024)
            return response.status, json.loads(raw.decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, None
    except Exception:
        return 0, None


def fetch_repo_metadata(owner: str, repo: str, *, fetcher=None) -> dict:
    """Read the repo's public facts from GitHub; raise on 404, fall back otherwise."""
    fetch = fetcher or _get_json
    base = f"https://api.github.com/repos/{owner}/{repo}"
    status, payload = fetch(base)
    if status == 404:
        raise GithubProjectError("این ریپو در گیت‌هاب پیدا نشد؛ آدرس رو چک کن.", field="url")
    if status != 200 or not isinstance(payload, dict):
        return {"available": False}
    info = parse_repo_payload(payload)
    info["available"] = True
    release_status, release_payload = fetch(f"{base}/releases/latest")
    if release_status == 200 and isinstance(release_payload, dict):
        info.update(parse_release_payload(release_payload, info.get("url") or ""))
    return info
