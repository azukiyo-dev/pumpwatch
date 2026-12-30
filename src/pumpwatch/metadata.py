"""Download the description and social links of a token.

The address comes from whoever launched the token, so it cannot be trusted: only
public addresses are allowed, and only a small answer is read.
"""

import ipaddress
import json
from urllib.parse import urljoin, urlsplit

import aiohttp

from pumpwatch import config

MAX_BYTES = 200_000
MAX_REDIRECTS = 3


class PublicResolver(aiohttp.ThreadedResolver):
    """Refuse names that point to this computer or to the local network."""

    async def resolve(self, host, *args, **kwargs):
        found = await super().resolve(host, *args, **kwargs)
        if not all(ipaddress.ip_address(entry["host"]).is_global for entry in found):
            raise OSError(f"{host} is not a public address")
        return found


def new_session():
    return aiohttp.ClientSession(
        connector=aiohttp.TCPConnector(resolver=PublicResolver()),
        timeout=aiohttp.ClientTimeout(total=8),
    )


def is_allowed(url):
    try:
        parts = urlsplit(url)
    except ValueError:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    try:
        return ipaddress.ip_address(parts.hostname).is_global
    except ValueError:
        return True  # a name, checked by PublicResolver


async def fetch(session, url):
    """Return the useful fields of the metadata file, or None."""
    _, is_ipfs, file = url.partition("/ipfs/")
    if is_ipfs and (body := await download(session, config.IPFS_GATEWAY + file)):
        return parse(body)
    body = await download(session, url)
    return parse(body) if body else None


async def download(session, url):
    for _ in range(MAX_REDIRECTS + 1):
        if not is_allowed(url):
            return None
        async with session.get(url, allow_redirects=False) as response:
            if response.status in (301, 302, 303, 307, 308):
                url = urljoin(url, response.headers.get("Location", ""))
                continue
            if response.status != 200:
                return None
            body = b""
            async for chunk in response.content.iter_chunked(16_384):
                body += chunk
                if len(body) > MAX_BYTES:
                    return None
            return body
    return None


def parse(body):
    try:
        data = json.loads(body)
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    return {
        "twitter": data.get("twitter"),
        "telegram": data.get("telegram"),
        "website": data.get("website"),
        "description": str(data.get("description") or "")[:200],
    }
