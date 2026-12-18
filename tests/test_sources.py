"""Unit tests for cnpj_intel.sources discovery, fetching, and demo seeding."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
import time
import zipfile
import zlib
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx
import pytest

from cnpj_intel import sources
from cnpj_intel.sources import (
    DEMO_ARCHIVES,
    MAX_PROPFIND_BYTES,
    discover_archives,
    fetch_archive,
    month_end,
    seed_demo_archives,
    validate_month,
    validate_name,
)


def _read_zip_rows(zip_path: Path) -> list[list[str]]:
    with zipfile.ZipFile(zip_path) as archive:
        members = [m for m in archive.infolist() if not m.is_dir()]
        assert len(members) == 1
        with archive.open(members[0]) as raw:
            text = io.TextIOWrapper(raw, encoding="latin-1", newline="")
            return list(csv.reader(text, delimiter=";", quotechar='"', doublequote=True))


@pytest.mark.parametrize("month", ["2026-01", "2024-02", "2026-11", "2025-12"])
def test_validate_month_accepts_valid(month: str) -> None:
    assert validate_month(month) == month


@pytest.mark.parametrize(
    "bad_month",
    ["2026-13", "2026-00", "../2026-11", "2026-11/../", "202611", "2026-1", "", "abcd-ef"],
)
def test_validate_month_rejects_invalid(bad_month: str) -> None:
    with pytest.raises(ValueError, match="Invalid month"):
        validate_month(bad_month)


@pytest.mark.parametrize(
    "name",
    ["Cnaes.zip", "Municipios.zip", "Naturezas.zip", "Empresas0.zip", "Estabelecimentos9.zip"],
)
def test_validate_name_accepts_known(name: str) -> None:
    assert validate_name(name) == name


@pytest.mark.parametrize(
    "bad_name",
    [
        "../Estabelecimentos1.zip",
        "Empresas10.zip",
        "Estabelecimentos10.zip",
        "Desconhecido.zip",
        "Empresas0.zip/../../x",
        "",
    ],
)
def test_validate_name_rejects_unknown(bad_name: str) -> None:
    with pytest.raises(ValueError, match="Unknown source archive"):
        validate_name(bad_name)


@pytest.mark.parametrize(
    ("month", "expected"),
    [
        ("2024-02", "2024-02-29"),
        ("2025-02", "2025-02-28"),
        ("2026-04", "2026-04-30"),
        ("2026-11", "2026-11-30"),
        ("2026-12", "2026-12-31"),
    ],
)
def test_month_end(month: str, expected: str) -> None:
    assert month_end(month) == expected


def test_seed_demo_archives_deterministic_and_idempotent(tmp_path: Path) -> None:
    root_a = tmp_path / "a"
    root_b = tmp_path / "b"

    names_a = seed_demo_archives(root_a, "2026-11")
    names_b = seed_demo_archives(root_b, "2026-11")
    assert names_a == sorted(DEMO_ARCHIVES)
    assert names_b == sorted(DEMO_ARCHIVES)
    assert len(names_a) == 9

    folder_a = root_a / "raw" / "2026-11"
    for name in DEMO_ARCHIVES:
        assert (folder_a / name).is_file()
        assert _read_zip_rows(folder_a / name) == _read_zip_rows(root_b / "raw" / "2026-11" / name)

    # Idempotent re-run leaves existing files untouched when force=False.
    sentinel = folder_a / "Cnaes.zip"
    mtime_before = sentinel.stat().st_mtime_ns
    bytes_before = sentinel.read_bytes()
    seed_demo_archives(root_a, "2026-11", force=False)
    assert sentinel.stat().st_mtime_ns == mtime_before
    assert sentinel.read_bytes() == bytes_before


def test_seed_demo_archives_edge_cases_and_leading_zeros(tmp_path: Path) -> None:
    seed_demo_archives(tmp_path, "2026-11")
    folder = tmp_path / "raw" / "2026-11"

    emp0 = _read_zip_rows(folder / "Empresas0.zip")
    emp1 = _read_zip_rows(folder / "Empresas1.zip")
    all_emp = emp0 + emp1
    assert len(all_emp) == 1002

    # Leading zeros preserved.
    assert emp0[0][0] == "00000001"
    assert emp0[1][0] == "00000002"

    # Conflicting duplicate for 00000001 across Empresas0 and Empresas1.
    rows_0001 = [row for row in all_emp if row[0] == "00000001"]
    assert len(rows_0001) == 2
    assert rows_0001[0][2] != rows_0001[1][2]

    # Identical duplicate for 00000002 across Empresas0 and Empresas1.
    rows_0002 = [row for row in all_emp if row[0] == "00000002"]
    assert len(rows_0002) == 2
    assert rows_0002[0] == rows_0002[1]

    # Establishments contain EX, empty UF, empty data_inicio_atividade, and leading zeros.
    estabs = [row for i in range(4) for row in _read_zip_rows(folder / f"Estabelecimentos{i}.zip")]
    assert len(estabs) == 2000
    assert estabs[0][0] == "00000001"
    assert estabs[0][1] == "0001"
    assert any(row[19] == "EX" for row in estabs)
    assert any(row[19] == "" for row in estabs)
    assert any(row[10] == "" for row in estabs)


class _FakeStreamResponse:
    def __init__(
        self,
        *,
        status_code: int = 200,
        headers: dict[str, str] | None = None,
        chunks: list[bytes] | None = None,
    ) -> None:
        self.status_code = status_code
        self.headers = headers or {}
        self._chunks = chunks or []

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://example.test/")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("HTTP error", request=request, response=response)

    def iter_bytes(self, _chunk_size: int = 65536) -> Iterator[bytes]:
        yield from self._chunks


class _FakeHttpxClient:
    def __init__(
        self,
        responses: list[_FakeStreamResponse],
        recorded: list[tuple[str, str]],
    ) -> None:
        self._responses = responses
        self._recorded = recorded

    def __enter__(self) -> _FakeHttpxClient:
        return self

    def __exit__(self, *args: object) -> bool:
        return False

    @contextmanager
    def stream(self, method: str, url: str, **_kwargs: Any) -> Generator[_FakeStreamResponse]:
        self._recorded.append((method, url))
        yield self._responses.pop(0)


def test_discover_archives_demo_and_offline(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Offline mode"):
        discover_archives(tmp_path, "2026-11", offline=True)

    names = discover_archives(tmp_path, "2026-11", mode="demo")
    assert names == sorted(DEMO_ARCHIVES)

    # Offline returns only known cached ZIPs.
    (tmp_path / "raw" / "2026-11" / "Unknown.zip").write_bytes(b"ignored")
    assert discover_archives(tmp_path, "2026-11", offline=True) == sorted(DEMO_ARCHIVES)


def test_discover_archives_receita_propfind_and_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    xml = (
        b'<?xml version="1.0" encoding="utf-8"?>'
        b'<d:multistatus xmlns:d="DAV:">'
        b"<d:response><d:href>/public.php/dav/files/X/2026-11/</d:href></d:response>"
        b"<d:response><d:href>/public.php/dav/files/X/2026-11/Empresas0.zip</d:href></d:response>"
        b"<d:response><d:href>/public.php/dav/files/X/2026-11/Cnaes.zip</d:href></d:response>"
        b"<d:response><d:href>/public.php/dav/files/X/2026-11/Extra.zip</d:href></d:response>"
        b"</d:multistatus>"
    )
    responses = [
        _FakeStreamResponse(status_code=429),
        _FakeStreamResponse(status_code=503),
        _FakeStreamResponse(status_code=200, chunks=[xml[:50], xml[50:]]),
    ]
    recorded: list[tuple[str, str]] = []
    sleeps: list[int] = []

    monkeypatch.setattr(
        sources.httpx,
        "Client",
        lambda **_kwargs: _FakeHttpxClient(responses, recorded),
    )
    monkeypatch.setattr(sources, "_retry_sleep", lambda attempt: sleeps.append(attempt))

    names = discover_archives(tmp_path, "2026-11", mode="receita")
    assert names == ["Cnaes.zip", "Empresas0.zip"]
    assert sleeps == [0, 1]
    assert len(recorded) == 3
    assert all(method == "PROPFIND" for method, _ in recorded)


@pytest.mark.parametrize(
    "bad_xml",
    [
        b'<?xml version="1.0"?><!DOCTYPE foo><d:multistatus xmlns:d="DAV:"/>',
        b'<?xml version="1.0"?><!ENTITY xxe "bad"><d:multistatus xmlns:d="DAV:"/>',
    ],
)
def test_discover_archives_rejects_unsafe_xml(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, bad_xml: bytes
) -> None:
    responses = [_FakeStreamResponse(status_code=200, chunks=[bad_xml])]
    monkeypatch.setattr(
        sources.httpx,
        "Client",
        lambda **_kwargs: _FakeHttpxClient(responses, []),
    )
    with pytest.raises(ValueError, match="unsafe XML"):
        discover_archives(tmp_path, "2026-11", mode="receita")


def test_discover_archives_rejects_oversized_propfind(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    header_too_big = [
        _FakeStreamResponse(
            status_code=200,
            headers={"content-length": str(MAX_PROPFIND_BYTES + 1)},
            chunks=[],
        )
    ]
    monkeypatch.setattr(
        sources.httpx,
        "Client",
        lambda **_kwargs: _FakeHttpxClient(header_too_big, []),
    )
    with pytest.raises(ValueError, match="16 MiB"):
        discover_archives(tmp_path, "2026-11", mode="receita")

    stream_too_big = [
        _FakeStreamResponse(
            status_code=200,
            chunks=[b"x" * (MAX_PROPFIND_BYTES + 1)],
        )
    ]
    monkeypatch.setattr(
        sources.httpx,
        "Client",
        lambda **_kwargs: _FakeHttpxClient(stream_too_big, []),
    )
    with pytest.raises(ValueError, match="16 MiB"):
        discover_archives(tmp_path, "2026-11", mode="receita")


def test_fetch_archive_receita_streams_and_updates_manifest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload_a = b"PK\x03\x04fake-zip-chunk-1"
    payload_b = b"fake-zip-chunk-2"
    full_payload = payload_a + payload_b
    responses = [
        _FakeStreamResponse(
            status_code=200,
            headers={"content-length": str(len(full_payload)), "etag": '"etag-123"'},
            chunks=[payload_a, payload_b],
        )
    ]
    recorded: list[tuple[str, str]] = []
    monkeypatch.setattr(
        sources.httpx,
        "Client",
        lambda **_kwargs: _FakeHttpxClient(responses, recorded),
    )

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")
    assert out_path == tmp_path / "raw" / "2026-11" / "Cnaes.zip"
    assert out_path.read_bytes() == full_payload
    assert recorded == [
        ("GET", f"{sources.BASE_URL}2026-11/Cnaes.zip"),
    ]

    manifest_path = out_path.parent / ".manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["Cnaes.zip"] == {
        "sha256": hashlib.sha256(full_payload).hexdigest(),
        "etag": '"etag-123"',
        "size_bytes": len(full_payload),
    }


def test_fetch_archive_receita_content_length_mismatch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    responses = [
        _FakeStreamResponse(
            status_code=200,
            headers={"content-length": "999"},
            chunks=[b"short"],
        )
    ]
    monkeypatch.setattr(
        sources.httpx,
        "Client",
        lambda **_kwargs: _FakeHttpxClient(responses, []),
    )

    with pytest.raises(ValueError, match="Download size mismatch"):
        fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    target = tmp_path / "raw" / "2026-11" / "Cnaes.zip"
    assert not target.exists()
    assert not (target.parent / ".manifest.json").exists()


class _FakeRangeResponse:
    def __init__(
        self,
        *,
        status_code: int,
        headers: dict[str, str],
        chunks: list[bytes],
    ) -> None:
        self.status_code = status_code
        self.headers = headers
        self._chunks = chunks

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            request = httpx.Request("GET", "https://example.test/")
            response = httpx.Response(self.status_code, request=request)
            raise httpx.HTTPStatusError("HTTP error", request=request, response=response)

    def iter_bytes(self, _chunk_size: int = 65536) -> Iterator[bytes]:
        yield from self._chunks


class _FakeRangeServer:
    """Thread-safe fake WebDAV server honouring (or ignoring) HTTP Range requests."""

    def __init__(
        self,
        payload: bytes,
        *,
        honor_ranges: bool = True,
        etag: str = '"etag-range"',
        delays: dict[int, float] | None = None,
        corrupt_starts: set[int] | None = None,
    ) -> None:
        self.payload = payload
        self.honor_ranges = honor_ranges
        self.etag = etag
        self.delays = delays or {}
        self.corrupt_starts = corrupt_starts or set()
        self.requests: list[dict[str, str | None]] = []
        self._lock = threading.Lock()

    def respond(self, method: str, url: str, headers: dict[str, str]) -> _FakeRangeResponse:
        range_header = headers.get("Range")
        with self._lock:
            self.requests.append({"method": method, "url": url, "range": range_header})

        if range_header is not None and self.honor_ranges:
            assert range_header.startswith("bytes=")
            start_raw, end_raw = range_header.removeprefix("bytes=").split("-")
            start = int(start_raw)
            end = min(int(end_raw), len(self.payload) - 1)
            body = bytearray(self.payload[start : end + 1])
            if start in self.corrupt_starts and body:
                body = body[: len(body) // 2]
            delay = self.delays.get(start, 0.0)
            if delay:
                time.sleep(delay)
            return _FakeRangeResponse(
                status_code=206,
                headers={
                    "content-range": f"bytes {start}-{end}/{len(self.payload)}",
                    "content-length": str(len(body)),
                    "etag": self.etag,
                },
                chunks=[bytes(body[:512]), bytes(body[512:])] if body else [],
            )

        delay = self.delays.get(0, 0.0)
        if delay:
            time.sleep(delay)
        return _FakeRangeResponse(
            status_code=200,
            headers={"content-length": str(len(self.payload)), "etag": self.etag},
            chunks=[self.payload[:512], self.payload[512:]] if self.payload else [],
        )


class _FakeRangeClient:
    def __init__(self, server: _FakeRangeServer) -> None:
        self._server = server
        self.closed = False

    def __enter__(self) -> _FakeRangeClient:
        return self

    def __exit__(self, *args: object) -> bool:
        self.closed = True
        return False

    def close(self) -> None:
        self.closed = True

    @contextmanager
    def stream(
        self,
        method: str,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        **_kwargs: Any,
    ) -> Generator[_FakeRangeResponse]:
        yield self._server.respond(method, url, headers or {})


def _patch_range_server(monkeypatch: pytest.MonkeyPatch, server: _FakeRangeServer) -> None:
    monkeypatch.setattr(sources.httpx, "Client", lambda **_kwargs: _FakeRangeClient(server))
    monkeypatch.setattr(sources, "_retry_sleep", lambda _attempt: None)


def test_fetch_archive_receita_parallel_ranges_assembles_chunks_in_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = bytes((index * 37 + index // 251) % 256 for index in range(10_000))
    server = _FakeRangeServer(payload)
    _patch_range_server(monkeypatch, server)
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 4096)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "3")
    # Chunk 1 replies slower than chunk 2 so completion order differs from byte order.
    server.delays = {4096: 0.05}

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == payload
    assert zlib.crc32(out_path.read_bytes()) == zlib.crc32(payload)
    assert sorted(request["range"] or "" for request in server.requests) == [
        "bytes=0-4095",
        "bytes=4096-8191",
        "bytes=8192-9999",
    ]
    assert all(request["method"] == "GET" for request in server.requests)

    manifest = json.loads((out_path.parent / ".manifest.json").read_text(encoding="utf-8"))
    assert manifest["Cnaes.zip"] == {
        "sha256": hashlib.sha256(payload).hexdigest(),
        "etag": '"etag-range"',
        "size_bytes": len(payload),
    }
    leftovers = [p.name for p in out_path.parent.iterdir() if ".download" in p.name]
    assert leftovers == []


def test_fetch_archive_receita_range_ignored_falls_back_to_single_stream(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = bytes((index * 13) % 256 for index in range(9_000))
    server = _FakeRangeServer(payload, honor_ranges=False)
    _patch_range_server(monkeypatch, server)
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 4096)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "3")

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == payload
    assert zlib.crc32(out_path.read_bytes()) == zlib.crc32(payload)
    # Server ignored Range and replied 200 with the full body: no extra chunk requests.
    assert len(server.requests) == 1
    assert server.requests[0]["method"] == "GET"
    manifest = json.loads((out_path.parent / ".manifest.json").read_text(encoding="utf-8"))
    assert manifest["Cnaes.zip"]["sha256"] == hashlib.sha256(payload).hexdigest()


def test_fetch_archive_receita_small_file_stays_single_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = b"PK\x03\x04small-archive-body"
    server = _FakeRangeServer(payload, honor_ranges=True)
    _patch_range_server(monkeypatch, server)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "4")

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == payload
    assert len(server.requests) == 1


def test_fetch_archive_receita_parallel_chunk_size_mismatch_cleans_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = bytes(index % 251 for index in range(10_000))
    server = _FakeRangeServer(payload, corrupt_starts={4096})
    _patch_range_server(monkeypatch, server)
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 4096)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "3")

    with pytest.raises(ValueError, match="Download size mismatch"):
        fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    folder = tmp_path / "raw" / "2026-11"
    assert not (folder / "Cnaes.zip").exists()
    assert not (folder / ".manifest.json").exists()
    assert [p.name for p in folder.iterdir() if ".download" in p.name] == []


def test_fetch_archive_receita_parallel_ranges_preserves_zip_crc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cnpj_intel.ingest import iter_archive_rows

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("Cnaes.csv", b"0111301;Cultivo de arroz\n0115600;Cultivo de soja\n")
    payload = buffer.getvalue()
    server = _FakeRangeServer(payload)
    _patch_range_server(monkeypatch, server)
    # Split a tiny ZIP into several ranges so the parallel assembly path is exercised.
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 32)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "4")

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == payload
    assert zlib.crc32(out_path.read_bytes()) == zlib.crc32(payload)
    assert len(server.requests) > 1
    rows = list(iter_archive_rows(out_path, "Cnaes.zip"))
    assert rows == [("0111301", "Cultivo de arroz"), ("0115600", "Cultivo de soja")]


def test_fetch_archive_receita_parallel_ranges_still_rejects_bad_crc(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from cnpj_intel.ingest import iter_archive_rows

    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_STORED) as archive:
        archive.writestr("Cnaes.csv", b"0111301;Cultivo de arroz\n")
    corrupted = bytearray(buffer.getvalue())
    corrupted[corrupted.index(b"Cultivo")] ^= 0xFF

    server = _FakeRangeServer(bytes(corrupted))
    _patch_range_server(monkeypatch, server)
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 32)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "4")

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == bytes(corrupted)
    with pytest.raises((zipfile.BadZipFile, ValueError), match="CRC"):
        list(iter_archive_rows(out_path, "Cnaes.zip"))


@pytest.mark.parametrize(
    ("raw", "expected"),
    [(None, 2), ("", 2), ("abc", 2), ("1", 1), ("4", 4), ("99", 4), ("-3", 1)],
)
def test_download_concurrency_env_clamped(
    monkeypatch: pytest.MonkeyPatch, raw: str | None, expected: int
) -> None:
    if raw is None:
        monkeypatch.delenv("CNPJ_DOWNLOAD_CONCURRENCY", raising=False)
    else:
        monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", raw)
    assert sources._download_concurrency() == expected


def test_fetch_archive_receita_concurrency_one_never_sends_range(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = bytes(index % 251 for index in range(9_000))
    server = _FakeRangeServer(payload)
    _patch_range_server(monkeypatch, server)
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 4096)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "1")

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == payload
    assert len(server.requests) == 1
    assert server.requests[0]["range"] is None


class _StreamTracker:
    def __init__(self) -> None:
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    def enter(self) -> None:
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)

    def leave(self) -> None:
        with self._lock:
            self.active -= 1


class _BarrierRangeServer(_FakeRangeServer):
    """Holds chunks 1 and 2 at a barrier that only opens after chunk 0 is consumed."""

    def __init__(self, payload: bytes, barrier: threading.Barrier) -> None:
        super().__init__(payload)
        self.barrier = barrier
        self.chunk0_done = threading.Event()
        self.parallel_starts: list[int] = []
        self.tracker = _StreamTracker()
        self._seen_lock = threading.Lock()

    def respond(self, method: str, url: str, headers: dict[str, str]) -> _FakeRangeResponse:
        range_header = headers.get("Range")
        start = 0
        if range_header is not None:
            start = int(range_header.removeprefix("bytes=").split("-")[0])
        if start != 0:
            assert self.chunk0_done.wait(timeout=3.0), "chunk 0 never finished"
            self.barrier.wait()
            with self._seen_lock:
                self.parallel_starts.append(start)
        response = super().respond(method, url, headers)
        original_iter = response.iter_bytes

        def iter_bytes(_chunk_size: int = 65536) -> Iterator[bytes]:
            self.tracker.enter()
            try:
                if start != 0:
                    # Ensure chunks 1 and 2 overlap while streaming their bodies.
                    time.sleep(0.05)
                yield from original_iter(_chunk_size)
            finally:
                self.tracker.leave()
                if start == 0:
                    self.chunk0_done.set()

        response.iter_bytes = iter_bytes
        return response


def test_fetch_archive_receita_concurrency_two_runs_chunks_in_parallel(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payload = bytes((index * 53 + index // 173) % 256 for index in range(12_288))
    barrier = threading.Barrier(2, timeout=3.0)
    server = _BarrierRangeServer(payload, barrier)
    _patch_range_server(monkeypatch, server)
    monkeypatch.setattr(sources, "DOWNLOAD_RANGE_PART_BYTES", 4096)
    monkeypatch.setenv("CNPJ_DOWNLOAD_CONCURRENCY", "2")

    out_path = fetch_archive(tmp_path, "2026-11", "Cnaes.zip", mode="receita")

    assert out_path.read_bytes() == payload
    assert sorted(server.parallel_starts) == [4096, 8192]
    assert server.tracker.max_active == 2
    assert server.tracker.active == 0
