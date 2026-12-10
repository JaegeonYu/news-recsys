from __future__ import annotations

import hashlib


def url_hash(url: str) -> str:
    """중복 판정 키: URL의 SHA-256(hex 64자).

    PR 03에서 URL 정규화(스킴·추적 파라미터·끝 슬래시 등)를 거친 뒤 해시하도록 바뀐다.
    지금은 같은 글이 HN에서 두 번 수집되는 경우만 막는다.
    """
    return hashlib.sha256(url.encode("utf-8")).hexdigest()
