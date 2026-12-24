"""Read-only source preview. Does not import the publisher, Sheets or X."""
import argparse
from dataclasses import asdict, dataclass
import http.client
import ipaddress
import json
from pathlib import Path
import socket
import ssl
import sys
import tomllib
from urllib.parse import urljoin, urlsplit

from lxml import etree, html

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 2 * 1024 * 1024


@dataclass(frozen=True)
class Item:
    source: str
    title: str
    url: str
    date: str  # Source text; not a verified event start time.


def target(url):
    if not isinstance(url, str) or any(c.isspace() or ord(c)<32 or c=="\\" for c in url):
        raise ValueError("invalid URL")
    u = urlsplit(url)
    if (u.scheme != "https" or not u.hostname or u.username is not None
            or u.port not in (None, 443) or not u.hostname.isascii() or '%' in u.hostname):
        raise ValueError("HTTPS on port 443 required")
    return u


def fetch(url):
    """Pin one verified public address. No proxy, redirect, cookies or auth."""
    u = target(url)
    addresses = socket.getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    ips = [ipaddress.ip_address(a[4][0]) for a in addresses]
    if not ips or any(not ip.is_global or ip.is_multicast or ip.is_reserved
                      or getattr(ip, "ipv4_mapped", None) for ip in ips):
        raise ValueError("non-public destination")
    conn = http.client.HTTPSConnection(u.hostname, timeout=12)
    with socket.create_connection((str(ips[0]), 443), timeout=12) as sock:
        try:
            conn.sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
            conn.request("GET", (u.path or "/") + ("?" + u.query if u.query else ""),
                         headers={"User-Agent": "TweepyBot-Preview/1.0", "Connection": "close"})
            with conn.getresponse() as response:
                if response.status != 200:
                    raise ValueError(f"HTTP {response.status}")
                data = response.read(MAX_BYTES + 1)
                if len(data) > MAX_BYTES:
                    raise ValueError("response too large")
                return data
        finally:
            conn.close()


def field(obj, key):
    for part in key.split(".") if key else ():
        if not isinstance(obj, dict) or part not in obj:
            return None
        obj = obj[part]
    return obj


def rows(cfg, data):
    kind = cfg["kind"]
    if kind == "json":
        items = field(json.loads(data), cfg.get("items", ""))
        if not isinstance(items, list):
            raise ValueError("JSON list not found")
        for obj in items:
            yield (field(obj, cfg["title"]), field(obj, cfg["link"]),
                   field(obj, cfg["date"]) if cfg.get("date") else "")
    elif kind == "rss":
        parser = etree.XMLParser(load_dtd=False, no_network=True, resolve_entities=False)
        root = etree.fromstring(data, parser)
        if root.getroottree().docinfo.doctype:
            raise ValueError("DTD not supported")
        for item in root.findall(".//{*}item") + root.findall(".//{*}entry"):
            link = next((x for x in item.findall("{*}link")
                         if x.get("rel", "alternate") == "alternate"), None)
            url = (link.get("href") or link.text) if link is not None else None
            yield (item.findtext("{*}title"), url, item.findtext("{*}pubDate")
                   or item.findtext("{*}published") or item.findtext("{*}updated"))
    elif kind == "html":
        doc = html.fromstring(data.decode(cfg.get("encoding", "utf-8")))
        for anchor in doc.iter("a"):
            if cfg["link_class"] in anchor.get("class", "").split():
                yield anchor.text_content(), anchor.get("href"), anchor.get("data-date")
    else:
        raise ValueError("unsupported source type")


def preview(name, cfg, loader=fetch):
    if type(cfg.get("enabled")) is not bool:
        raise ValueError("enabled must be boolean")
    if not cfg["enabled"]:
        return []
    limit = cfg.get("limit", 10)
    if type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError("limit must be 1..100")
    if cfg["kind"] not in ("rss", "json", "html"):
        raise ValueError("unsupported source type")
    base = target(cfg["url"])
    result, seen = [], set()
    for title, link, date in rows(cfg, loader(cfg["url"])):
        if not isinstance(title, str) or not isinstance(link, str):
            continue
        title = " ".join(title.split())
        link = link.strip()
        if not title or not link or link.startswith("#"):
            continue
        try:
            item = target(urljoin(cfg["url"], link))
        except ValueError:
            continue
        url = item._replace(fragment="").geturl()
        if item.hostname != base.hostname or url in seen:
            continue
        seen.add(url)
        result.append(Item(name, title, url, date.strip() if isinstance(date, str) else ""))
        if len(result) == limit:
            break
    return result


def main():
    parser = argparse.ArgumentParser(description="Preview one source as JSON Lines")
    parser.add_argument("name")
    parser.add_argument("--config", type=Path, default=ROOT / "sources.toml")
    parser.add_argument("--fixture", type=Path, help="local file only, no network")
    args = parser.parse_args()
    cfg = tomllib.loads(args.config.read_text(encoding="utf-8"))["sources"][args.name]
    if args.fixture:
        cfg = dict(cfg, enabled=True)
        items = preview(args.name, cfg, lambda _: args.fixture.read_bytes())
    else:
        items = preview(args.name, cfg)
    if not cfg["enabled"]:
        print("DISABLED", file=sys.stderr)
    elif not items:
        sys.exit("No matching items; check source and field settings")
    for item in items:
        print(json.dumps(asdict(item), ensure_ascii=False))


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        sys.exit("Source preview failed: " + type(exc).__name__)
