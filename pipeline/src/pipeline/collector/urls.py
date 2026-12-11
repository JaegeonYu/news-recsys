"""URL 정리와 중복 판정 키.

같은 글이 여러 모양의 URL로 들어온다:
  https://Example.com/post/?utm_source=hn#comments
  http://www.example.com/post
두 단계로 나눠 다룬다.
  clean_url  저장·표시용. 추적 파라미터와 #조각만 없앤다. 원래 주소로 그대로 열린다.
  dedup_key  중복 판정용. 같은 글일 가능성이 높은 차이(http/https, www, 끝 슬래시, 파라미터 순서)까지 지운다.
             사람에게 보여주지 않으므로 실제로 열리지 않는 모양이어도 된다.
"""
from __future__ import annotations

import hashlib
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# 글 내용과 상관없이 유입 경로만 기록하는 파라미터.
# `ref`는 GitHub의 ?ref=브랜치처럼 내용을 바꾸는 경우가 있어 지우지 않는다.
TRACKING_PARAMS = frozenset({
    "fbclid", "gclid", "dclid", "msclkid", "igshid", "yclid",
    "mc_cid", "mc_eid", "_hsenc", "_hsmi", "mkt_tok", "ref_src", "ref_url",
})
TRACKING_PREFIXES = ("utm_",)
DEFAULT_PORTS = {"http": 80, "https": 443}


def _is_tracking(name: str, value: str) -> bool:
    n = name.lower()
    if n == "source":
        # Medium 피드 링크의 ?source=rss----… 만 지운다. 다른 source 값은 의미가 있을 수 있다.
        return value.lower().startswith("rss")
    return n in TRACKING_PARAMS or n.startswith(TRACKING_PREFIXES)


def clean_url(url: str) -> str:
    """스킴·호스트 소문자, 기본 포트·#조각·추적 파라미터·계정 정보(user:pw@) 제거.
    나머지 파라미터 순서는 유지한다. 포트가 숫자가 아니거나 범위를 벗어나면 ValueError.
    """
    parts = urlsplit(url.strip())
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower().rstrip(".")
    if ":" in host:  # IPv6 주소: hostname은 대괄호를 떼고 주므로 다시 붙인다
        host = f"[{host}]"
    port = parts.port
    netloc = host if port is None or port == DEFAULT_PORTS.get(scheme) else f"{host}:{port}"
    pairs = parse_qsl(parts.query, keep_blank_values=True)
    kept = [(k, v) for k, v in pairs if not _is_tracking(k, v)]
    # 지운 게 없으면 원래 문자열을 그대로 둔다 (다시 인코딩하면 '?a'가 '?a='로 바뀌는 등 모양이 달라진다)
    query = parts.query if len(kept) == len(pairs) else urlencode(kept)
    return urlunsplit((scheme, netloc, parts.path or "/", query, ""))


def dedup_key(url: str) -> str:
    """clean_url에 더해 https 통일, www. 제거, 끝 슬래시 제거, 파라미터 정렬."""
    parts = urlsplit(clean_url(url))
    host = parts.netloc.removeprefix("www.")
    path = parts.path.rstrip("/") or "/"
    query = urlencode(sorted(parse_qsl(parts.query, keep_blank_values=True)))
    return urlunsplit(("https", host, path, query, ""))


def url_hash(url: str) -> str:
    """중복 판정 키의 SHA-256(hex 64자). articles.url_hash UNIQUE 제약이 이 값으로 중복을 막는다."""
    return hashlib.sha256(dedup_key(url).encode("utf-8")).hexdigest()
