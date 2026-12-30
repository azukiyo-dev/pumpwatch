import asyncio
import json

import pytest

from pumpwatch import config, metadata


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/a.json",
        "http://192.168.1.1/",
        "http://[::1]/",
        "http://169.254.169.254/latest",
        "file:///etc/passwd",
        "ipfs://something",
        "https://",
        "http://[broken",
    ],
)
def test_refused_addresses(url):
    assert not metadata.is_allowed(url)


def test_public_addresses():
    assert metadata.is_allowed("https://ipfs.io/ipfs/abc")
    assert metadata.is_allowed("http://1.1.1.1/")


def test_name_pointing_to_this_computer_is_refused():
    async def resolve():
        return await metadata.PublicResolver().resolve("localhost", 80)

    with pytest.raises(OSError, match="not a public address"):
        asyncio.run(resolve())


def test_parse():
    body = json.dumps({"twitter": "x", "description": "a" * 500, "other": 1}).encode()
    found = metadata.parse(body)
    assert found["twitter"] == "x"
    assert found["website"] is None
    assert len(found["description"]) == 200
    assert metadata.parse(b"<html>") is None
    assert metadata.parse(b"[1]") is None


class Response:
    def __init__(self, status=200, body=b"", location=None):
        self.status = status
        self.headers = {"Location": location} if location else {}
        self.body = body
        self.content = self

    async def iter_chunked(self, size):
        for start in range(0, len(self.body), size):
            yield self.body[start : start + size]

    async def __aenter__(self):
        return self

    async def __aexit__(self, *error):
        pass


class Session:
    """Answer from a dictionary instead of the network."""

    def __init__(self, pages):
        self.pages = pages
        self.asked = []

    def get(self, url, allow_redirects):
        assert not allow_redirects
        self.asked.append(url)
        return self.pages.get(url, Response(404))


def fetch(pages, url):
    session = Session(pages)
    return asyncio.run(metadata.fetch(session, url)), session.asked


GOOD = b'{"twitter": "x"}'


def test_ipfs_links_use_the_chosen_gateway():
    url = config.IPFS_GATEWAY + "abc"
    found, asked = fetch({url: Response(body=GOOD)}, "https://ipfs.io/ipfs/abc")
    assert found["twitter"] == "x"
    assert asked == [url]


def test_ipfs_falls_back_to_the_original_link():
    url = "https://example.com/ipfs/abc"
    found, _ = fetch({url: Response(body=GOOD)}, url)
    assert found["twitter"] == "x"


def test_redirects_are_checked_too():
    start = "https://example.com/a"
    pages = {
        start: Response(302, location="/b"),
        "https://example.com/b": Response(302, location="http://127.0.0.1/secret"),
        "http://127.0.0.1/secret": Response(body=GOOD),
    }
    found, asked = fetch(pages, start)
    assert found is None
    assert asked == [start, "https://example.com/b"]


def test_endless_redirects_and_big_answers_are_refused():
    url = "https://example.com/a"
    assert fetch({url: Response(302, location=url)}, url)[0] is None
    big = json.dumps({"description": "a" * metadata.MAX_BYTES}).encode()
    assert fetch({url: Response(body=big)}, url)[0] is None
