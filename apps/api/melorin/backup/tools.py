"""Thin, safe wrappers around the external tools the engine needs: PostgreSQL clients, ``age`` and ``rclone``.

Rules every wrapper follows: no secret in argv (the DB password goes through a 0600 ``PGPASSFILE``), a hard timeout that kills the whole
process group, a minimal environment, and failures reported as ``BackupToolError`` carrying only the tail of stderr.
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import shutil
import signal
import tempfile
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, TypeVar
from urllib.parse import parse_qs, unquote, urlparse

from melorin.backup.errors import BackupConfigError, BackupToolError

T = TypeVar("T")

_PG_SCHEMES = {"postgresql", "postgresql+asyncpg", "postgres"}
_SSL_MODES = {"disable", "allow", "prefer", "require", "verify-ca", "verify-full"}
_STDERR_TAIL = 1500


@dataclass(frozen=True)
class PgTarget:
    host: str
    port: int
    user: str
    password: str
    database: str
    sslmode: str | None = None

    def with_database(self, database: str) -> PgTarget:
        return PgTarget(self.host, self.port, self.user, self.password, database, self.sslmode)


def parse_database_url(url: str) -> PgTarget:
    """Accepts the URL forms Melorin uses (``postgresql+asyncpg://`` included). Anything else, notably SQLite, is a configuration error:
    the backup engine is for PostgreSQL only."""
    parsed = urlparse(url)
    if parsed.scheme not in _PG_SCHEMES:
        raise BackupConfigError(
            "MELORIN_DATABASE_URL must be a PostgreSQL URL (backups are not available on the SQLite development database)"
        )
    database = unquote(parsed.path.lstrip("/"))
    if not (parsed.hostname and parsed.username and parsed.password and database):
        raise BackupConfigError("MELORIN_DATABASE_URL must be a complete PostgreSQL URL (host, user, password and database)")
    ssl_values = parse_qs(parsed.query).get("sslmode")
    sslmode = ssl_values[0] if ssl_values else None
    if sslmode is not None and sslmode not in _SSL_MODES:
        raise BackupConfigError(f"unsupported sslmode {sslmode!r} in MELORIN_DATABASE_URL")
    return PgTarget(parsed.hostname, parsed.port or 5432, unquote(parsed.username), unquote(parsed.password), database, sslmode)


def _pgpass_escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace(":", "\\:")


@contextlib.contextmanager
def passfile(target: PgTarget, directory: Path) -> Iterator[Path]:
    """A 0600 PGPASSFILE valid for every database of the target (so the same file serves createdb/restore/rename)."""
    fd, name = tempfile.mkstemp(prefix=".pgpass-", dir=directory)
    path = Path(name)
    try:
        with os.fdopen(fd, "w") as handle:
            handle.write(":".join(_pgpass_escape(str(v)) for v in (target.host, target.port, "*", target.user, target.password)) + "\n")
        path.chmod(0o600)
        yield path
    finally:
        path.unlink(missing_ok=True)


def pg_env(target: PgTarget, passfile_path: Path) -> dict[str, str]:
    env = {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "PGPASSFILE": str(passfile_path),
        "PGHOST": target.host,
        "PGPORT": str(target.port),
        "PGUSER": target.user,
        "PGDATABASE": target.database,
        "PGCONNECT_TIMEOUT": "15",
        "LC_ALL": "C.UTF-8",
    }
    if target.sslmode:
        env["PGSSLMODE"] = target.sslmode
    return env


def pg_client(tool: str, server_version_num: int | None) -> str:
    """Path of ``tool`` from the client whose major matches the SERVER.

    The runtime image ships clients 16 and 17 and Debian's ``pg_wrapper`` picks the newest, whose dumps a PostgreSQL 16 server cannot
    restore (``SET transaction_timeout``). Dumping with the matching major keeps every backup restorable on the same server version.
    """
    if server_version_num:
        major = server_version_num // 10000
        candidate = Path(f"/usr/lib/postgresql/{major}/bin/{tool}")
        if candidate.is_file() and os.access(candidate, os.X_OK):
            return str(candidate)
    found = shutil.which(tool)
    if not found:
        raise BackupConfigError(f"{tool} is not installed (the PostgreSQL client is required)")
    return found


def require_tool(name: str) -> str:
    found = shutil.which(name)
    if not found:
        raise BackupConfigError(f"{name} is not installed")
    return found


def _tail(raw: bytes) -> str:
    return raw.decode(errors="replace").strip()[-_STDERR_TAIL:]


async def _kill_group(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is None:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(proc.pid, signal.SIGKILL)
        await proc.wait()


async def run(argv: Sequence[str], *, env: Mapping[str, str], timeout: float, what: str, check: bool = True) -> tuple[int, str, str]:
    """Run one tool to completion in its own session; returns ``(returncode, stdout, stderr)``."""
    proc = await asyncio.create_subprocess_exec(
        *argv,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=dict(env),
        start_new_session=True,
    )
    try:
        out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except BaseException as exc:  # timeout or cancellation: never leave the tool running
        await _kill_group(proc)
        if isinstance(exc, TimeoutError):
            raise BackupToolError(f"{what} timed out after {timeout:.0f}s and was killed") from exc
        raise
    code = proc.returncode if proc.returncode is not None else -1
    if check and code != 0:
        raise BackupToolError(f"{what} failed (exit {code}): {_tail(err) or '<no output>'}")
    return code, out.decode(errors="replace"), _tail(err)


async def age_encrypt(recipients_file: Path, out_path: Path, produce: Callable[[BinaryIO], None], *, timeout: float) -> None:
    """Stream whatever ``produce`` writes (in a worker thread) through ``age`` into ``out_path``. No plaintext touches the disk.

    A failing producer must NOT yield a valid-looking truncated archive, so on any error the output file is removed.
    """
    age = require_tool("age")
    read_fd, write_fd = os.pipe()
    try:
        proc = await asyncio.create_subprocess_exec(
            age,
            "--encrypt",
            "--recipients-file",
            str(recipients_file),
            "--output",
            str(out_path),
            stdin=read_fd,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
    except BaseException:
        os.close(write_fd)
        raise
    finally:
        os.close(read_fd)

    def _write() -> None:
        with os.fdopen(write_fd, "wb") as sink:
            produce(sink)

    producer = asyncio.ensure_future(asyncio.to_thread(_write))
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        await producer
    except BaseException as exc:
        await _kill_group(proc)
        producer.cancel()
        with contextlib.suppress(BaseException):
            await producer
        out_path.unlink(missing_ok=True)
        if isinstance(exc, TimeoutError):
            raise BackupToolError(f"age timed out after {timeout:.0f}s and was killed") from exc
        if isinstance(exc, BrokenPipeError):
            raise BackupToolError("age stopped reading its input (check the recipients file)") from exc
        raise
    if proc.returncode != 0:
        out_path.unlink(missing_ok=True)
        raise BackupToolError(f"age failed (exit {proc.returncode}): {_tail(err) or '<no output>'}")


async def age_decrypt(identity_file: Path, source: Path, consume: Callable[[BinaryIO], T], *, timeout: float) -> T:
    """Run ``age --decrypt`` and hand its plaintext stream to ``consume`` in a worker thread. ``consume`` must read to EOF."""
    age = require_tool("age")
    read_fd, write_fd = os.pipe()
    try:
        proc = await asyncio.create_subprocess_exec(
            age,
            "--decrypt",
            "--identity",
            str(identity_file),
            str(source),
            stdin=asyncio.subprocess.DEVNULL,
            stdout=write_fd,
            stderr=asyncio.subprocess.PIPE,
            start_new_session=True,
        )
    except BaseException:
        os.close(read_fd)
        raise
    finally:
        os.close(write_fd)

    def _read() -> T:
        with os.fdopen(read_fd, "rb") as stream:
            try:
                return consume(stream)
            finally:  # drain so a consumer that stopped early never leaves age blocked on a full pipe
                while stream.read(1 << 20):
                    pass

    consumer = asyncio.ensure_future(asyncio.to_thread(_read))
    try:
        _, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        outcome: T | BaseException
        try:
            outcome = await consumer
        except Exception as exc:
            outcome = exc
    except BaseException as exc:
        await _kill_group(proc)
        consumer.cancel()
        with contextlib.suppress(BaseException):
            await consumer
        if isinstance(exc, TimeoutError):
            raise BackupToolError(f"age timed out after {timeout:.0f}s and was killed") from exc
        raise
    if proc.returncode != 0:  # age's own diagnosis (wrong identity, corrupt file) beats a parser error on the empty stream
        raise BackupToolError(f"age could not decrypt {source.name} (exit {proc.returncode}): {_tail(err) or '<no output>'}")
    if isinstance(outcome, BaseException):
        raise outcome
    return outcome
