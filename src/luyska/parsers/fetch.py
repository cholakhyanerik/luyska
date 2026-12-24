"""Fetch source pages for the parsers (LUY-022, D-051).

One `Fetcher` per job holds one HTTP client (keep-alive between pages), used as a context
manager. `get(url, validators)` returns a `Page`; the API is synchronous, the client inside is
`httpx.AsyncClient` on the fetcher's own event loop (`asyncio.Runner`) so that each attempt
runs under a true wall-clock limit (`asyncio.timeout`): httpx's own timeouts bound one network
operation each, and a server that answers a little at a time — headers a byte at a time,
endless `100 Continue` responses, a redirect chain — would hold a synchronous client forever.

- Only `https://` URLs on `ALLOWED_HOSTS` (default port, no user info) are requested; a
  script run by hand may give its own `hosts` instead, the app never does. Hosts
  are compared as httpx's raw ASCII bytes, never IDNA-decoded (decoding raises on hostile
  `xn--` labels and quotes them). Redirects are followed here, not by httpx (which reads every
  redirect's body whole): at most `MAX_REDIRECTS`, each `Location` checked by a response hook
  before httpx parses it, no redirect body read. A request hook checks every request of the
  client again. Anything else raises `ForeignURLError` without a request.
- Conditional GET: the caller passes the `Validators` (ETag, Last-Modified) of its last copy;
  a 304 gives a `Page` without content (`modified` false). ENA sends neither header (checked
  2026-12-19), so its pages always come back whole; changes are found by the parsers'
  content hashes (`Outage.content_hash`), never by hashing the page (its `__VIEWSTATE`).
- 429, 500, 502, 503, 504, timeouts and network errors are retried: `ATTEMPTS` in all, with
  `BACKOFF` between them, or the server's `Retry-After` when longer. A `Retry-After` beyond
  `RETRY_AFTER_MAX` ends the fetch at once: the cron calls again in 30 minutes. Other
  statuses, and errors of our own request, fail at once.
- Each attempt — connection, TLS, redirects, headers and body — has `ATTEMPT_DEADLINE` in all,
  and 10 s per network operation; the body is capped at `limit` bytes (`MAX_BODY`). Only
  `identity` is accepted: no decompression bomb, and ENA does not compress anyway.
- `Page.charset` is one of `CHARSETS` (named by a fixed table of spellings) or None: decode
  the content yourself (`content.decode(page.charset or "utf-8", errors="replace")`); never
  let a header or the page's `<meta>` pick a codec (`punycode` takes hours on 4 MB).

Only `FetchError` leaves `get()`. Its messages hold only our own text and checked values
(status codes, exception class names, numbers), never response text, a header value or a
redirect's target: they are logged and may reach an alert. `Page.url` and `Page.validators`
come from the server: never log them; store the URL you asked for as an outage's source.
"""

import asyncio
import codecs
import gc
import logging
import re
import time
from collections.abc import Callable, Collection, Mapping
from contextlib import aclosing
from dataclasses import dataclass
from pathlib import PurePath
from types import TracebackType
from typing import Final, Self

import httpx

from luyska.version import VERSION

logger = logging.getLogger(__name__)

# Hosts the parsers may request. A new source adds its host here, after review (security rules:
# SSRF); redirects to any other host are refused.
ALLOWED_HOSTS: Final = frozenset({"www.ena.am"})
_ALLOWED_RAW_HOSTS: Final = frozenset(host.encode("ascii") for host in ALLOWED_HOSTS)
SITE: Final = "https://luyska.com"  # D-026; the User-Agent names the app, never a person

TIMEOUT: Final = httpx.Timeout(10.0)  # connect, read, write and pool, each
ATTEMPT_DEADLINE: Final = 20.0  # seconds for one whole attempt, redirects included
ATTEMPTS: Final = 3
BACKOFF: Final = (2.0, 5.0)  # seconds before attempts 2, 3, …
RETRY_AFTER_MAX: Final = 30.0
RETRY_STATUSES: Final = frozenset({429, 500, 502, 503, 504})
MAX_REDIRECTS: Final = 3
MAX_BODY: Final = 4 * 1024 * 1024  # ENA's Armenian log page: 0.4 MB with 2 100 rows (2026-12-19)

# An ETag or Last-Modified value we store and send back: printable ASCII, bounded, no space at
# either end (h11 refuses such header values, and that error would be retried).
VALIDATOR: Final = re.compile(r"[\x21-\x7e](?:[\x20-\x7e]{0,198}[\x21-\x7e])?")
# Text encodings a source may name, by the spellings we accept (lower case), each mapped to
# Python's canonical name; anything else gives None. A fixed table: `codecs.lookup()` caches
# every name it is given, misses included, for the life of the process.
_CHARSET_SPELLINGS: Final = (
    "utf-8", "utf8", "us-ascii", "ascii", "iso-8859-1", "iso8859-1", "latin-1", "latin1",
    "windows-1252", "cp1252", "windows-1251", "cp1251", "koi8-r",
)  # fmt: skip
_CHARSET_NAMES: Final = {name: codecs.lookup(name).name for name in _CHARSET_SPELLINGS}
CHARSETS: Final = frozenset(_CHARSET_NAMES.values())


class FetchError(RuntimeError):
    """The page could not be fetched; the message holds only our own text and checked values."""


class ForeignURLError(FetchError):
    """A URL outside the allow-list (also a redirect's target); it was never requested."""


class _RetryableError(FetchError):
    """A failure worth another attempt (busy server, timeout, network error)."""

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after


@dataclass(frozen=True, slots=True)
class Validators:
    """What a conditional GET sends back: the last copy's `ETag` and `Last-Modified`."""

    etag: str | None = None
    last_modified: str | None = None

    def __post_init__(self) -> None:
        for value in (self.etag, self.last_modified):
            if value is not None and not VALIDATOR.fullmatch(value):
                raise ValueError(
                    "a validator must be printable ASCII, at most 200 characters, "
                    "without spaces at either end"
                )

    def request_headers(self) -> dict[str, str]:
        headers = {}
        if self.etag:
            headers["If-None-Match"] = self.etag
        if self.last_modified:
            headers["If-Modified-Since"] = self.last_modified
        return headers

    def updated(self, headers: Mapping[str, str]) -> Validators:
        """The validators a response carries; a header it lacks (or garbles) keeps ours."""
        return Validators(
            etag=_validator(headers.get("etag")) or self.etag,
            last_modified=_validator(headers.get("last-modified")) or self.last_modified,
        )


NO_VALIDATORS: Final = Validators()


@dataclass(frozen=True, slots=True)
class Page:
    """A fetched page: `content` is None when the server answered 304 Not Modified."""

    url: str  # after redirects: an allowed URL, but path and query are the server's
    content: bytes | None
    charset: str | None  # one of `CHARSETS`, from Content-Type; None when absent or other
    validators: Validators

    @property
    def modified(self) -> bool:
        return self.content is not None


def _validator(value: str | None) -> str | None:
    value = (value or "").strip()
    return value if VALIDATOR.fullmatch(value) else None


def check_url(url: httpx.URL, hosts: Collection[bytes] = _ALLOWED_RAW_HOSTS) -> None:
    """Raise `ForeignURLError` unless `url` is an `https://` URL on one of `hosts`."""
    if (
        url.scheme != "https"
        or url.raw_host not in hosts  # bytes: `url.host` would IDNA-decode
        or url.port not in (None, 443)
        or url.userinfo
    ):
        raise ForeignURLError("URL outside the allow-list")


def redirect_target(
    url: httpx.URL, location: str, hosts: Collection[bytes] = _ALLOWED_RAW_HOSTS
) -> httpx.URL:
    """The URL a redirect from `url` points at, if it is allowed; never echoes `location`."""
    try:
        target = url.join(location.strip())
    except httpx.InvalidURL, ValueError:  # IDNA errors are ValueErrors
        raise ForeignURLError("redirect to something that is not a URL") from None
    check_url(target, hosts)
    return target


def user_agent() -> str:
    return f"Luyska/{VERSION} (+{SITE})"


def retry_after(response: httpx.Response) -> float | None:
    """`Retry-After` in seconds; the HTTP-date form and odd values give None (our backoff)."""
    value = response.headers.get("retry-after", "").strip()
    if value.isascii() and value.isdigit() and len(value) <= 9:  # "²".isdigit() is true
        return float(value)
    return None


def _charset(response: httpx.Response) -> str | None:
    return _CHARSET_NAMES.get((response.charset_encoding or "").strip().lower())


def _where(exc: BaseException) -> str:
    """File name and line where `exc` was raised: enough to find our own bug, no message."""
    tb = exc.__traceback__
    while tb is not None and tb.tb_next is not None:
        tb = tb.tb_next
    return f"{PurePath(tb.tb_frame.f_code.co_filename).name}:{tb.tb_lineno}" if tb else "?"


async def _read(response: httpx.Response, limit: int) -> bytes:
    length = response.headers.get("content-length", "").strip()
    if length.isascii() and length.isdigit() and (len(length) > 18 or int(length) > limit):
        raise FetchError(f"page larger than {limit} bytes")
    chunks: list[bytes] = []
    size = 0
    async with aclosing(response.aiter_bytes()) as body:  # closed now, also when we stop early
        async for chunk in body:
            size += len(chunk)
            if size > limit:
                raise FetchError(f"page larger than {limit} bytes")
            chunks.append(chunk)
    return b"".join(chunks)


class Fetcher:
    """One HTTP client for a whole job; see the module docstring."""

    def __init__(
        self,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        attempts: int = ATTEMPTS,
        sleep: Callable[[float], None] = time.sleep,
        hosts: Collection[str] = ALLOWED_HOSTS,
    ) -> None:
        if attempts < 1:
            raise ValueError("attempts must be at least 1")
        if isinstance(hosts, str):  # a set of its letters
            raise TypeError("hosts must be a collection of host names")
        self._hosts = frozenset(host.encode("ascii") for host in hosts)
        self.attempts = attempts
        self.sleep = sleep
        self._runner = asyncio.Runner()
        self._client = httpx.AsyncClient(
            headers={"User-Agent": user_agent(), "Accept-Encoding": "identity"},
            timeout=TIMEOUT,
            follow_redirects=False,  # `_follow` follows them, checked and unread
            event_hooks={"request": [self._check_request], "response": [self._check_response]},
            transport=transport,
            trust_env=False,  # no proxy, .netrc or certificate paths from the environment
        )
        self._closed = False

    async def _check_request(self, request: httpx.Request) -> None:
        check_url(request.url, self._hosts)  # a backstop: every request, before it is sent

    async def _check_response(self, response: httpx.Response) -> None:
        # Response hooks run before httpx parses `Location` for `next_request`, which raises a
        # protocol error (retried) on a malformed one or an IDNA error on a hostile host.
        if response.has_redirect_location:
            redirect_target(response.request.url, response.headers["location"], self._hosts)

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._runner.run(self._client.aclose())
        finally:
            self._runner.close()
            # A TLS handshake cut by the deadline leaves its socket to the garbage collector:
            # httpcore closes it on `Exception` only, and cancellation is a `BaseException`.
            gc.collect()

    def get(
        self, url: str, validators: Validators = NO_VALIDATORS, *, limit: int = MAX_BODY
    ) -> Page:
        """Fetch `url`, retrying what may pass; raise `FetchError` when it cannot be had."""
        if self._closed:
            raise RuntimeError("the fetcher is closed")
        try:
            target = httpx.URL(url)
        except httpx.InvalidURL, ValueError:
            raise ForeignURLError("not a URL") from None
        check_url(target, self._hosts)
        for attempt in range(1, self.attempts + 1):
            try:
                return self._runner.run(self._attempt(target, validators, limit))
            except _RetryableError as exc:
                wait = exc.retry_after
                if wait is not None and wait > RETRY_AFTER_MAX:
                    raise FetchError(f"{exc}; the server asks to wait {wait:.0f} s") from None
                if attempt == self.attempts:
                    raise FetchError(f"gave up after {self.attempts} attempts ({exc})") from None
                delay = max(BACKOFF[min(attempt, len(BACKOFF)) - 1], wait or 0.0)
                logger.info(
                    "fetch %s%s: %s; attempt %d of %d in %.0f s",
                    target.host,  # an allowed host: plain ASCII
                    target.path,  # ours; never the query string
                    str(exc),  # the text: a record that kept the exception would keep its
                    # traceback and the cancelled sockets in it (captured or breadcrumbed logs)
                    attempt + 1,
                    self.attempts,
                    delay,
                )
                self.sleep(delay)
        raise AssertionError("unreachable")

    async def _attempt(self, url: httpx.URL, validators: Validators, limit: int) -> Page:
        try:
            async with asyncio.timeout(ATTEMPT_DEADLINE):
                return await self._follow(url, validators, limit)
        except FetchError:
            raise
        except TimeoutError:
            raise _RetryableError(f"attempt took longer than {ATTEMPT_DEADLINE:g} s") from None
        except (httpx.LocalProtocolError, httpx.UnsupportedProtocol) as exc:  # ours: no retry
            raise FetchError(f"request refused ({type(exc).__name__})") from None
        except httpx.TransportError as exc:  # timeouts, refused connections, broken streams
            raise _RetryableError(type(exc).__name__) from None
        except Exception as exc:  # only `FetchError` leaves; never the exception's own text
            logger.warning("fetch: unexpected %s at %s", type(exc).__name__, _where(exc))
            raise FetchError(type(exc).__name__) from None

    async def _follow(self, url: httpx.URL, validators: Validators, limit: int) -> Page:
        headers = validators.request_headers()
        for _ in range(MAX_REDIRECTS + 1):
            request = self._client.build_request("GET", url, headers=headers)
            response = await self._client.send(request, stream=True)
            try:
                if not response.has_redirect_location:
                    return await self._page(response, url, validators, limit)
                url = redirect_target(url, response.headers["location"], self._hosts)
            finally:
                await response.aclose()
        raise FetchError(f"more than {MAX_REDIRECTS} redirects")

    async def _page(
        self, response: httpx.Response, url: httpx.URL, validators: Validators, limit: int
    ) -> Page:
        status = response.status_code
        if status in RETRY_STATUSES:
            raise _RetryableError(f"HTTP {status}", retry_after=retry_after(response))
        if status == 304:
            if not validators.request_headers():
                raise FetchError("HTTP 304 to a request without validators")
            return Page(str(url), None, None, validators.updated(response.headers))
        if status != 200:
            raise FetchError(f"HTTP {status}")
        if response.headers.get("content-encoding", "").strip().lower() not in ("", "identity"):
            raise FetchError("unsupported content encoding")
        content = await _read(response, limit)
        return Page(str(url), content, _charset(response), NO_VALIDATORS.updated(response.headers))
