from __future__ import annotations

import pytest

from pipeline.collector.urls import clean_url, dedup_key, url_hash


@pytest.mark.parametrize("raw, cleaned", [
    # 추적 파라미터와 #조각 제거, 나머지 파라미터는 순서 유지
    ("https://ex.com/a?utm_source=hn&id=3&utm_medium=x#top", "https://ex.com/a?id=3"),
    ("https://ex.com/a?fbclid=1&b=2&a=1", "https://ex.com/a?b=2&a=1"),
    # Medium 피드의 source=rss… 만 지우고, ref와 다른 source 값은 남긴다
    ("https://medium.com/p/x-1?source=rss----4505f82a2dbd---4", "https://medium.com/p/x-1"),
    ("https://github.com/o/r/blob/x?ref=v1", "https://github.com/o/r/blob/x?ref=v1"),
    ("https://ex.com/a?source=docs", "https://ex.com/a?source=docs"),
    # IPv6 주소는 대괄호 유지, 계정 정보 제거, 호스트 끝의 점 제거
    ("http://[::1]:8080/a", "http://[::1]:8080/a"),
    ("http://[2001:DB8::1]/a", "http://[2001:db8::1]/a"),
    ("http://user:pw@ex.com/a", "http://ex.com/a"),
    ("https://ex.com./a", "https://ex.com/a"),
    # 호스트·스킴 소문자, 기본 포트 제거, 기본 포트가 아니면 유지
    ("HTTPS://Ex.COM:443/Path", "https://ex.com/Path"),
    ("http://ex.com:8080/a", "http://ex.com:8080/a"),
    # 빈 경로는 /
    ("https://ex.com", "https://ex.com/"),
    # 지운 파라미터가 없으면 쿼리 문자열을 손대지 않는다
    ("https://ex.com/s?q=a%20b&flag", "https://ex.com/s?q=a%20b&flag"),
])
def test_clean_url(raw, cleaned):
    assert clean_url(raw) == cleaned


@pytest.mark.parametrize("variant", [
    "https://example.com/post",
    "http://example.com/post",
    "https://www.example.com/post",
    "https://example.com/post/",
    "https://EXAMPLE.com/post?utm_source=rss",
    "https://example.com/post#comments",
])
def test_same_article_variants_share_hash(variant):
    assert url_hash(variant) == url_hash("https://example.com/post")


def test_param_order_does_not_matter_for_dedup():
    assert dedup_key("https://ex.com/a?b=2&a=1") == dedup_key("https://ex.com/a?a=1&b=2")


@pytest.mark.parametrize("a, b", [
    ("https://ex.com/post/1", "https://ex.com/post/2"),
    ("https://ex.com/a?id=1", "https://ex.com/a?id=2"),
    ("https://ex.com/Post", "https://ex.com/post"),          # 경로는 대소문자를 구분한다
    ("https://blog.ex.com/a", "https://ex.com/a"),           # www. 외의 하위 도메인은 다른 사이트
    ("https://news.ycombinator.com/item?id=1", "https://news.ycombinator.com/item?id=2"),
])
def test_different_articles_keep_different_hash(a, b):
    assert url_hash(a) != url_hash(b)


@pytest.mark.parametrize("bad", ["http://ex.com:abc/a", "http://ex.com:99999/a", "http://[::1/a"])
def test_invalid_url_raises_value_error(bad):
    with pytest.raises(ValueError):
        url_hash(bad)


def test_clean_url_is_stable():
    # 저장한 URL로 다시 해시를 계산해도 같은 키가 나와야 한다
    for u in ["http://[::1]:8080/a?utm_source=x", "https://medium.com/p/x?source=rss-1", "https://Ex.com./a/"]:
        assert clean_url(clean_url(u)) == clean_url(u)
        assert url_hash(clean_url(u)) == url_hash(u)


def test_hash_is_64_hex():
    h = url_hash("https://ex.com/")
    assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)
