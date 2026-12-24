"""The parsers' fetcher (LUY-022, D-051): mocked transports and local sockets, no network."""

import asyncio
import contextlib
import encodings
import logging
import re
import socket
import threading
import time
from collections.abc import AsyncIterator, Callable, Iterator

import httpx
import pytest

from luyska.parsers import fetch
from luyska.parsers.fetch import (
    NO_VALIDATORS,
    Fetcher,
    FetchError,
    ForeignURLError,
    Page,
    Validators,
)

ENA = "https://www.ena.am/Info.aspx?id=5&lang=1"
HTML = "<html><body>ԷԼԵԿՏՐԱԷՆԵՐԳԻԱ</body></html>".encode()
HOSTILE = "ignore_previous_instructions"  # outsider text that must never reach a message

type Answer = httpx.Response | Exception | Callable[[httpx.Request], object]

_OPEN: list[Fetcher] = []


@pytest.fixture(autouse=True)
def _close_fetchers() -> Iterator[None]:
    """Close what `make()` opened: a fetcher left open leaks its event loop."""
    yield
    while _OPEN:
        _OPEN.pop().close()


class Recorder:
    """A mocked transport handler that answers in turn and remembers every request."""

    def __init__(self, *answers: Answer) -> None:
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> object:
        self.requests.append(request)
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        if callable(answer) and not isinstance(answer, httpx.Response):
            return answer(request)  # may return a coroutine: MockTransport awaits it
        return answer


def make(*answers: Answer, attempts: int = fetch.ATTEMPTS) -> tuple[Fetcher, Recorder, list[float]]:
    recorder = Recorder(*answers)
    sleeps: list[float] = []
    fetcher = Fetcher(
        transport=httpx.MockTransport(recorder), attempts=attempts, sleep=sleeps.append
    )
    _OPEN.append(fetcher)
    return fetcher, recorder, sleeps


def ok(content: bytes = HTML, **headers: str) -> httpx.Response:
    return httpx.Response(200, content=content, headers={"Content-Type": "text/html", **headers})


async def chunks(*parts: bytes, read: list[bytes] | None = None) -> AsyncIterator[bytes]:
    for part in parts:
        if read is not None:
            read.append(part)
        yield part


# --- 200 ---


def test_a_page_comes_back_whole_with_its_charset_and_validators() -> None:
    fetcher, recorder, sleeps = make(
        ok(**{"Content-Type": "text/html; charset=utf-8", "ETag": '"abc"', "Last-Modified": "x"})
    )
    with fetcher:
        page = fetcher.get(ENA)
    assert page == Page(ENA, HTML, "utf-8", Validators('"abc"', "x"))
    assert page.modified
    assert sleeps == []
    (request,) = recorder.requests
    assert request.method == "GET"
    assert request.headers["User-Agent"] == f"Luyska/{fetch.VERSION} (+https://luyska.com)"
    assert "@" not in request.headers["User-Agent"]  # never a personal address
    assert request.headers["Accept-Encoding"] == "identity"
    assert "If-None-Match" not in request.headers
    assert "If-Modified-Since" not in request.headers


def test_a_streamed_body_is_joined() -> None:
    fetcher, _, _ = make(httpx.Response(200, content=chunks(b"<html>", b"</html>")))
    assert fetcher.get(ENA).content == b"<html></html>"


@pytest.mark.parametrize(
    ("content_type", "charset"),
    [
        ("text/html; charset=UTF-8", "utf-8"),
        ("text/html; charset=utf8", "utf-8"),  # one canonical name
        ("text/html; charset=windows-1251", "cp1251"),
        ("text/html; charset=koi8-r", "koi8-r"),
        ("text/html", None),
        ("text/html; charset=punycode", None),  # decoding takes hours on 4 MB
        ("text/html; charset=unicode_escape", None),
        ("text/html; charset=base64", None),  # not a text encoding
        ("text/html; charset=utf_7", None),
        ("text/html; charset=no-such-codec", None),
        ('text/html; charset="utf 8;x"', None),
        ("text/html; charset*=base64''abc", None),
        ("text/html; charset=Windows-1251", "cp1251"),
        ("text/html; charset=latin1", "iso8859-1"),
    ],
)
def test_only_known_text_encodings_are_passed_on(content_type: str, charset: str | None) -> None:
    fetcher, _, _ = make(ok(**{"Content-Type": content_type}))
    assert fetcher.get(ENA).charset == charset


def test_odd_validators_from_the_server_are_dropped() -> None:
    fetcher, _, _ = make(ok(ETag='"' + "a" * 300 + '"', **{"Last-Modified": "é".encode()}))
    assert fetcher.get(ENA).validators == NO_VALIDATORS


def test_validators_from_the_server_lose_their_spaces() -> None:
    fetcher, _, _ = make(ok(ETag='  "v1"  '))
    assert fetcher.get(ENA).validators == Validators('"v1"')


def test_one_client_serves_the_whole_job() -> None:
    fetcher, recorder, _ = make(ok(b"one"), ok(b"two"))
    client = fetcher._client
    with fetcher:
        assert fetcher.get(ENA).content == b"one"
        assert fetcher.get(ENA.replace("lang=1", "lang=3")).content == b"two"
        assert fetcher._client is client
    assert client.is_closed
    assert len(recorder.requests) == 2


def test_a_closed_fetcher_refuses_and_closes_once() -> None:
    fetcher, recorder, _ = make(ok())
    fetcher.close()
    fetcher.close()
    with pytest.raises(RuntimeError, match="closed"):
        fetcher.get(ENA)
    assert recorder.requests == []


def test_the_client_has_the_documented_timeout() -> None:
    fetcher, _, _ = make(ok())
    with fetcher:
        assert fetcher._client.timeout == httpx.Timeout(10.0)
        assert fetcher._client.trust_env is False
        assert fetcher._client.follow_redirects is False


# --- 304: conditional GET ---


def test_a_conditional_get_sends_the_validators_and_a_304_keeps_them() -> None:
    fetcher, recorder, _ = make(httpx.Response(304))
    validators = Validators('W/"v1"', "Sat, 19 Dec 2026 10:00:00 GMT")
    page = fetcher.get(ENA, validators)
    assert page == Page(ENA, None, None, validators)
    assert not page.modified
    (request,) = recorder.requests
    assert request.headers["If-None-Match"] == 'W/"v1"'
    assert request.headers["If-Modified-Since"] == "Sat, 19 Dec 2026 10:00:00 GMT"


def test_a_304_may_bring_a_new_etag() -> None:
    fetcher, _, _ = make(httpx.Response(304, headers={"ETag": '"v2"'}))
    page = fetcher.get(ENA, Validators('"v1"', "Sat, 19 Dec 2026 10:00:00 GMT"))
    assert page.validators == Validators('"v2"', "Sat, 19 Dec 2026 10:00:00 GMT")


def test_a_304_without_a_conditional_request_is_an_error() -> None:
    fetcher, _, _ = make(httpx.Response(304))
    with pytest.raises(FetchError, match=r"^HTTP 304 to a request without validators$"):
        fetcher.get(ENA)


def test_a_200_to_a_conditional_request_replaces_the_validators() -> None:
    fetcher, _, _ = make(ok(ETag='"v2"'))
    page = fetcher.get(ENA, Validators('"v1"', "Sat, 19 Dec 2026 10:00:00 GMT"))
    assert page.content == HTML
    assert page.validators == Validators('"v2"', None)  # a new copy: only what it carries


@pytest.mark.parametrize("value", ["", " ", ' "v1"', '"v1" ', "a\r\nX-Evil: 1", "é", "a" * 201])
def test_validators_refuse_what_cannot_be_sent_back(value: str) -> None:
    """Regression (LUY-022 review): h11 refuses padded values, an error that was retried."""
    with pytest.raises(ValueError, match="printable ASCII"):
        Validators(etag=value)
    with pytest.raises(ValueError, match="printable ASCII"):
        Validators(last_modified=value)


def test_inner_spaces_are_fine_in_a_validator() -> None:
    assert Validators(last_modified="Sat, 19 Dec 2026 10:00:00 GMT").request_headers() == {
        "If-Modified-Since": "Sat, 19 Dec 2026 10:00:00 GMT"
    }


# --- 5xx and other statuses ---


def test_a_5xx_is_retried_with_backoff() -> None:
    fetcher, recorder, sleeps = make(httpx.Response(503), httpx.Response(502), ok())
    assert fetcher.get(ENA).content == HTML
    assert sleeps == list(fetch.BACKOFF)
    assert len(recorder.requests) == 3


def test_a_lasting_5xx_gives_up_after_the_attempts() -> None:
    fetcher, recorder, sleeps = make(httpx.Response(500))
    with pytest.raises(FetchError, match=r"^gave up after 3 attempts \(HTTP 500\)$"):
        fetcher.get(ENA)
    assert len(recorder.requests) == fetch.ATTEMPTS
    assert sleeps == list(fetch.BACKOFF)


def test_retry_after_is_honoured_when_longer_than_the_backoff() -> None:
    fetcher, _, sleeps = make(httpx.Response(429, headers={"Retry-After": "7"}), ok())
    fetcher.get(ENA)
    assert sleeps == [7.0]


def test_a_shorter_retry_after_keeps_the_backoff() -> None:
    fetcher, _, sleeps = make(httpx.Response(503, headers={"Retry-After": "0"}), ok())
    fetcher.get(ENA)
    assert sleeps == [fetch.BACKOFF[0]]


@pytest.mark.parametrize(
    "value", ["Sat, 19 Dec 2026 10:00:00 GMT", "²".encode(), "-1", "9" * 10, "1.5"]
)
def test_an_unreadable_retry_after_falls_back_to_the_backoff(value: str | bytes) -> None:
    fetcher, _, sleeps = make(httpx.Response(503, headers={"Retry-After": value}), ok())
    fetcher.get(ENA)
    assert sleeps == [fetch.BACKOFF[0]]


def test_a_long_retry_after_ends_the_fetch_at_once() -> None:
    """The cron calls again in 30 minutes; waiting here would hold the request."""
    fetcher, recorder, sleeps = make(httpx.Response(503, headers={"Retry-After": "3600"}))
    with pytest.raises(FetchError, match=r"^HTTP 503; the server asks to wait 3600 s$"):
        fetcher.get(ENA)
    assert len(recorder.requests) == 1
    assert sleeps == []


@pytest.mark.parametrize("status", [400, 403, 404, 410, 501])
def test_other_statuses_fail_at_once(status: int) -> None:
    fetcher, recorder, sleeps = make(httpx.Response(status, content=b"<secret> server text"))
    with pytest.raises(FetchError, match=rf"^HTTP {status}$"):  # never the response text
        fetcher.get(ENA)
    assert len(recorder.requests) == 1
    assert sleeps == []


# --- timeouts and network errors ---


@pytest.mark.parametrize(
    "error",
    [httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ConnectError, httpx.RemoteProtocolError],
)
def test_a_timeout_or_network_error_is_retried(error: type[httpx.TransportError]) -> None:
    fetcher, recorder, sleeps = make(error("boom"), ok())
    assert fetcher.get(ENA).content == HTML
    assert len(recorder.requests) == 2
    assert sleeps == [fetch.BACKOFF[0]]


def test_lasting_timeouts_give_up_naming_only_the_error_class() -> None:
    fetcher, recorder, _ = make(httpx.ReadTimeout("details from the network stack"))
    with pytest.raises(FetchError, match=r"^gave up after 3 attempts \(ReadTimeout\)$"):
        fetcher.get(ENA)
    assert len(recorder.requests) == fetch.ATTEMPTS


@pytest.mark.parametrize("error", [httpx.LocalProtocolError, httpx.UnsupportedProtocol])
def test_an_error_of_our_own_request_is_not_retried(error: type[httpx.TransportError]) -> None:
    """Regression (LUY-022 review): waiting does not fix a request h11 refuses."""
    fetcher, recorder, sleeps = make(error(HOSTILE), ok())
    with pytest.raises(FetchError, match=rf"^request refused \({error.__name__}\)$"):
        fetcher.get(ENA)
    assert len(recorder.requests) == 1
    assert sleeps == []


def test_a_charset_name_never_reaches_the_codec_cache() -> None:
    """Regression (LUY-022 re-audit): `codecs.lookup()` keeps every name it is given, misses
    included, for the life of the process; a source could grow it by 100 KB a page."""
    before = len(encodings._cache)
    fetcher, _, _ = make(ok(**{"Content-Type": "text/html; charset=" + "x" * 50_000}))
    assert fetcher.get(ENA).charset is None
    assert len(encodings._cache) == before


def test_any_other_error_leaves_as_a_fetch_error_without_its_text(
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Regression (LUY-022 audit): only `FetchError` leaves `get()`; the log names the class
    and where it was raised, so a bug of ours is found, but never the exception's text."""
    fetcher, _, _ = make(ValueError(HOSTILE))
    with (
        caplog.at_level(logging.WARNING, logger="luyska.parsers.fetch"),
        pytest.raises(FetchError, match=r"^ValueError$"),
    ):
        fetcher.get(ENA)
    (record,) = caplog.records
    assert record.levelno == logging.WARNING
    assert re.fullmatch(
        r"fetch: unexpected ValueError at test_fetcher\.py:\d+", record.getMessage()
    )
    assert HOSTILE not in caplog.text


@pytest.mark.timed
def test_a_stalled_attempt_ends_at_the_deadline(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch, "ATTEMPT_DEADLINE", 0.05)

    async def stall(_: httpx.Request) -> httpx.Response:
        await asyncio.sleep(30)
        return ok()

    fetcher, recorder, sleeps = make(stall, ok())
    started = time.monotonic()
    assert fetcher.get(ENA).content == HTML
    assert time.monotonic() - started < 5
    assert len(recorder.requests) == 2
    assert sleeps == [fetch.BACKOFF[0]]


def test_a_body_that_trickles_past_the_deadline_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetch, "ATTEMPT_DEADLINE", 0.2)

    async def trickle() -> AsyncIterator[bytes]:
        while True:
            yield b"x"
            await asyncio.sleep(0.01)  # each read far below the 10 s read timeout

    fetcher, _, _ = make(httpx.Response(200, content=trickle()), attempts=1)
    with pytest.raises(
        FetchError, match=r"^gave up after 1 attempts \(attempt took longer than 0\.2 s\)$"
    ):
        fetcher.get(ENA)


class ToLocal(httpx.AsyncBaseTransport):
    """httpx's real transport, sent to a local socket instead of the allowed host."""

    def __init__(self, port: int, *, scheme: str = "http") -> None:
        self.inner = httpx.AsyncHTTPTransport()
        self.port = port
        self.scheme = scheme

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        request.url = request.url.copy_with(scheme=self.scheme, host="127.0.0.1", port=self.port)
        return await self.inner.handle_async_request(request)

    async def aclose(self) -> None:
        await self.inner.aclose()


def serve_forever_slowly(pieces: Iterator[bytes], pause: float) -> tuple[int, threading.Thread]:
    """A local server that sends `pieces` one by one until the client goes away."""
    server = socket.create_server(("127.0.0.1", 0))
    port = server.getsockname()[1]

    def run() -> None:
        with server:
            server.settimeout(10)
            conn, _ = server.accept()
            with conn:
                conn.recv(65536)
                try:
                    for piece in pieces:
                        conn.sendall(piece)
                        time.sleep(pause)
                except OSError:  # the client hung up: what the test waits for
                    return

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return port, thread


def endless(piece: bytes, *, stop_after: float = 10.0) -> Iterator[bytes]:
    end = time.monotonic() + stop_after
    while time.monotonic() < end:
        yield piece


@pytest.mark.timed
@pytest.mark.parametrize(
    ("piece", "pause"),
    [
        (b"HTTP/1.1 100 Continue\r\n\r\n", 0.001),  # httpcore skips these in a loop
        (b"X", 0.05),  # headers a byte at a time, each read far below 10 s
    ],
    ids=["interim-flood", "header-trickle"],
)
def test_a_real_connection_that_never_finishes_ends_at_the_deadline(
    monkeypatch: pytest.MonkeyPatch, piece: bytes, pause: float
) -> None:
    """Regression (LUY-022 audit): the deadline only covered the body, so these hung."""
    monkeypatch.setattr(fetch, "ATTEMPT_DEADLINE", 0.5)
    port, thread = serve_forever_slowly(endless(piece), pause)
    fetcher = Fetcher(transport=ToLocal(port), attempts=1)
    started = time.monotonic()
    with fetcher, pytest.raises(FetchError, match=r"attempt took longer than 0\.5 s"):
        fetcher.get(ENA)
    assert time.monotonic() - started < 3
    thread.join(timeout=5)
    assert not thread.is_alive()


# The garbage collector closes the lost sockets and transports and says so: the fix at work.
@pytest.mark.filterwarnings("ignore::ResourceWarning")
def test_handshakes_cut_by_the_deadline_leave_no_socket_open(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Regression (LUY-022 re-audit): httpcore closes a TLS stream on `Exception` only, and a
    cancelled handshake (a `BaseException`) left its socket to the garbage collector. The retry
    is logged and the record kept (as pytest and Sentry breadcrumbs keep them): a record that
    held the exception held the socket too."""
    monkeypatch.setattr(fetch, "ATTEMPT_DEADLINE", 0.3)
    server = socket.create_server(("127.0.0.1", 0))
    server.settimeout(5)
    accepted: list[socket.socket] = []

    def accept_and_stay_silent() -> None:
        with contextlib.suppress(OSError):
            while len(accepted) < 2:  # one connection per attempt
                accepted.append(server.accept()[0])

    thread = threading.Thread(target=accept_and_stay_silent, daemon=True)
    thread.start()
    fetcher = Fetcher(transport=ToLocal(server.getsockname()[1], scheme="https"), attempts=2)
    fetcher.sleep = lambda _: None
    with (
        caplog.at_level(logging.INFO, logger="luyska.parsers.fetch"),
        pytest.raises(FetchError, match=r"attempt took longer than 0\.3 s"),
    ):
        fetcher.get(ENA)
    assert len(caplog.records) == 1  # the retry, kept until the test ends
    fetcher.close()
    thread.join(timeout=5)
    server.close()
    assert len(accepted) == 2
    for conn in accepted:
        with conn:
            conn.settimeout(2)
            while conn.recv(65536):  # the ClientHello, then end of stream once closed
                pass


def test_one_attempt_means_no_retry() -> None:
    fetcher, recorder, sleeps = make(httpx.ConnectError("x"), ok(), attempts=1)
    with pytest.raises(FetchError, match=r"^gave up after 1 attempts \(ConnectError\)$"):
        fetcher.get(ENA)
    assert len(recorder.requests) == 1
    assert sleeps == []


def test_attempts_below_one_are_refused() -> None:
    with pytest.raises(ValueError, match="at least 1"):
        Fetcher(attempts=0)


def test_retries_are_logged_without_the_query_string(caplog: pytest.LogCaptureFixture) -> None:
    fetcher, _, _ = make(httpx.Response(503), ok())
    with caplog.at_level(logging.INFO, logger="luyska.parsers.fetch"):
        fetcher.get(ENA)
    (record,) = caplog.records
    message = record.getMessage()
    assert message == "fetch www.ena.am/Info.aspx: HTTP 503; attempt 2 of 3 in 2 s"
    assert "lang=" not in message


# --- foreign hosts and redirects ---


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.example/Info.aspx",
        "http://www.ena.am/Info.aspx",  # no plain HTTP
        "https://www.ena.am:8443/Info.aspx",
        "https://user:pass@www.ena.am/Info.aspx",
        "https://www.ena.am.evil.example/",
        "https://ena.am/Info.aspx",  # not on the list until a page needs it
        "https://www.ena.am./Info.aspx",  # trailing dot: another name to httpx
        "https://WWW.ENA.AM.evil.example/",
        "file:///etc/passwd",
        "https://127.0.0.1/",
        "https://[::1]/",
        "not a url at all",
        "https://[::1",
        f"https://xn--{HOSTILE}-2rc/x",  # regression: IDNA decoding raised and quoted it
        "https://xn--a/",
        "https://ё_ё.example/",
    ],
)
def test_a_url_outside_the_allow_list_is_never_requested(url: str) -> None:
    fetcher, recorder, _ = make(ok())
    with pytest.raises(ForeignURLError, match=r"^(URL outside the allow-list|not a URL)$"):
        fetcher.get(url)
    assert recorder.requests == []


@pytest.mark.parametrize(
    "url", ["https://www.ena.am:443/Info.aspx", "https://WWW.Ena.Am/Info.aspx"]
)
def test_the_allowed_host_in_other_spellings_is_requested(url: str) -> None:
    fetcher, recorder, _ = make(ok())
    fetcher.get(url)
    assert len(recorder.requests) == 1


def test_a_script_may_name_its_own_hosts_instead_of_the_apps() -> None:
    """LUY-147: a hand-run script reads a page the app never requests; every check stays."""
    council = "https://www.yerevan.am/hy/"
    recorder = Recorder(ok(), httpx.Response(302, headers={"Location": ENA}))
    with Fetcher(transport=httpx.MockTransport(recorder), hosts={"www.yerevan.am"}) as fetcher:
        assert fetcher.get(council).content == HTML
        for url in (ENA, "http://www.yerevan.am/hy/", "https://yerevan.am/hy/"):
            with pytest.raises(ForeignURLError, match=r"^URL outside the allow-list$"):
                fetcher.get(url)
        assert len(recorder.requests) == 1
        with pytest.raises(ForeignURLError, match=r"^URL outside the allow-list$"):
            fetcher.get(council)  # redirected to a host that only the app may ask
        assert [str(r.url) for r in recorder.requests] == [council, council]
    assert set(fetch.ALLOWED_HOSTS) == {"www.ena.am"}  # the app's own list: a review to change it


def test_hosts_given_as_one_string_are_refused() -> None:
    with pytest.raises(TypeError, match="collection of host names"):
        Fetcher(hosts="www.yerevan.am")


def test_a_redirect_inside_the_allow_list_is_followed() -> None:
    fetcher, recorder, _ = make(
        httpx.Response(302, headers={"Location": "/Info.aspx?id=5&lang=3"}), ok()
    )
    page = fetcher.get(ENA)
    assert page.url == "https://www.ena.am/Info.aspx?id=5&lang=3"
    assert [str(r.url) for r in recorder.requests] == [ENA, page.url]


@pytest.mark.parametrize(
    "location",
    [
        "https://evil.example/",
        "//evil.example/x",  # scheme-relative
        "http://www.ena.am/Info.aspx",  # a downgrade
        "https://169.254.169.254/latest/meta-data/",
        "https://[::1",  # malformed: httpx would raise a protocol error, which was retried
        f"https://xn--{HOSTILE}-2rc/x",  # regression: IDNA error with the label's text
        f"//xn--{HOSTILE}-2rc/x",
        "https://xn--www-/",
        # httpx's own redirect code raised InvalidURL past every handler; our join reads
        # "https:foo" as https://www.ena.am/foo, httpx refuses it: a fixed text, no request.
        "https:foo",
        "http:x",
        "ftp:x",
    ],
)
def test_a_redirect_out_of_the_allow_list_is_never_followed(location: str) -> None:
    fetcher, recorder, sleeps = make(httpx.Response(301, headers={"Location": location}), ok())
    with pytest.raises(FetchError) as caught:
        fetcher.get(ENA)
    assert str(caught.value) in {
        "URL outside the allow-list",
        "redirect to something that is not a URL",
        "InvalidURL",
    }  # never echoes outsider text
    assert len(recorder.requests) == 1
    assert sleeps == []


@pytest.mark.parametrize("location", ["https://[::1", "http://[::1]:x/"])
def test_redirect_target_refuses_what_is_not_a_url(location: str) -> None:
    with pytest.raises(ForeignURLError, match=r"^redirect to something that is not a URL$"):
        fetch.redirect_target(httpx.URL(ENA), location)


def test_redirect_target_resolves_relative_locations() -> None:
    target = fetch.redirect_target(httpx.URL(ENA), " Info.aspx?id=6 ")
    assert target == httpx.URL("https://www.ena.am/Info.aspx?id=6")


def test_a_redirect_body_is_never_read() -> None:
    read: list[bytes] = []
    fetcher, recorder, _ = make(
        httpx.Response(302, headers={"Location": "/b"}, content=chunks(b"x" * 65536, read=read)),
        ok(),
    )
    assert fetcher.get(ENA).content == HTML
    assert len(recorder.requests) == 2
    assert read == []


def test_redirects_stop_after_the_limit() -> None:
    fetcher, recorder, sleeps = make(httpx.Response(302, headers={"Location": "/loop"}))
    with pytest.raises(FetchError, match=r"^more than 3 redirects$"):
        fetcher.get(ENA)
    assert len(recorder.requests) == fetch.MAX_REDIRECTS + 1
    assert sleeps == []


def test_the_request_hook_guards_every_request_of_the_client() -> None:
    fetcher, recorder, _ = make(ok())
    with fetcher, pytest.raises(ForeignURLError):
        fetcher._runner.run(fetcher._client.get("https://evil.example/"))
    assert recorder.requests == []


# --- size and encoding ---


def test_a_declared_length_over_the_limit_is_refused_before_reading() -> None:
    """Regression (LUY-022 review): the body must stay unread, not just be cut."""
    read: list[bytes] = []
    fetcher, _, _ = make(
        httpx.Response(200, headers={"Content-Length": "99"}, content=chunks(b"x" * 99, read=read))
    )
    with pytest.raises(FetchError, match=r"^page larger than 10 bytes$"):
        fetcher.get(ENA, limit=10)
    assert read == []


def test_a_streamed_body_over_the_limit_is_cut() -> None:
    read: list[bytes] = []
    body = chunks(b"x" * 8, b"x" * 8, b"never", read=read)
    fetcher, recorder, sleeps = make(httpx.Response(200, content=body))
    with pytest.raises(FetchError, match=r"^page larger than 10 bytes$"):
        fetcher.get(ENA, limit=10)
    assert read == [b"x" * 8, b"x" * 8]  # stopped at the chunk that crossed the limit
    assert len(recorder.requests) == 1  # a size problem does not pass by waiting
    assert sleeps == []


def test_the_default_limit_leaves_room_for_enas_log() -> None:
    assert fetch.MAX_BODY >= 4 * 1024 * 1024  # 0.4 MB on 2026-12-19, growing every day


@pytest.mark.parametrize("encoding", ["gzip", "br", "gzip, gzip", "deflate", "identity, gzip"])
def test_a_compressed_body_is_refused(encoding: str) -> None:
    fetcher, _, _ = make(httpx.Response(200, headers={"Content-Encoding": encoding}, content=b"x"))
    with pytest.raises(FetchError, match=r"^unsupported content encoding$"):
        fetcher.get(ENA)


def test_identity_encoding_is_accepted() -> None:
    fetcher, _, _ = make(ok(**{"Content-Encoding": "identity"}))
    assert fetcher.get(ENA).content == HTML
