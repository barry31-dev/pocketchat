"""Provider configuration: one file, read once, validated before anything runs.

The file names the environment variable that holds the credential; it never
holds the credential itself. That split is what lets a config be committed,
shared and diffed without carrying a secret.
"""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import secrets
import stat
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

CONFIG_SCHEMA_VERSION = "2"
LEGACY_SCHEMA_VERSION = "1"
DEFAULT_TIMEOUT_SECONDS = 60
MIN_TIMEOUT_SECONDS = 1
MAX_TIMEOUT_SECONDS = 600
DEFAULT_MAX_CONTEXT_CHARS = 24000
DEFAULT_SUMMARY_PREFIX_CHARS = 160
DEFAULT_RETRY_MAX_ATTEMPTS = 1
DEFAULT_RETRY_BACKOFF_MS = 0
DEFAULT_FALLBACK_MAX_ATTEMPTS = 1
DEFAULT_MAX_TURN_TOKENS: Optional[int] = None
DEFAULT_MAX_SESSION_TOKENS: Optional[int] = None
DEFAULT_TOOL_CALL_MAX_COUNT = 2
DEFAULT_TOOL_RESULT_MAX_BYTES = 16 * 1024
MAX_ATTEMPTS = 5
MAX_RETRY_BACKOFF_MS = 60000

_ENV_VAR_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_URL_PATTERN = re.compile(r"^https?://\S+$")


class ConfigError(Exception):
    """Configuration is unusable. Raised before any network call is made."""


class ConfigWriteError(Exception):
    """A write refusal, or ``save outcome unknown`` after publication.

    An unknown outcome requires a read-only check before retrying or applying
    settings. Other codes do not claim a cooperating writer's draft was saved.
    """

    def __init__(self, code: str, message: str, fix: Optional[str] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.fix = fix


def _require_string(record: Dict[str, Any], key: str, where: str) -> str:
    value = record.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError("%s: %r must be a non-empty string" % (where, key))
    return value.strip()


def _optional_int(record: Dict[str, Any], key: str, where: str,
                 low: int, high: int, default: int) -> int:
    value = record.get(key)
    if value is None:
        return default
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError("%s: %r must be an integer" % (where, key))
    if not low <= value <= high:
        raise ConfigError("%s: %r must be between %d and %d" % (where, key, low, high))
    return value


def _optional_bool(record: Dict[str, Any], key: str, where: str,
                  default: bool) -> bool:
    value = record.get(key)
    if value is None:
        return default
    if not isinstance(value, bool):
        raise ConfigError("%s: %r must be a boolean" % (where, key))
    return value


def _optional_price(record: Dict[str, Any], key: str, where: str) -> Optional[float]:
    value = record.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError("%s: %r must be a number" % (where, key))
    price = float(value)
    if price < 0:
        raise ConfigError("%s: %r must not be negative" % (where, key))
    return price


def _optional_string_list(record: Dict[str, Any], key: str,
                          where: str) -> List[str]:
    value = record.get(key)
    if value is None:
        return []
    if not isinstance(value, list):
        raise ConfigError("%s: %r must be a list" % (where, key))
    result = []
    for item in value:
        if not isinstance(item, str) or not item.strip():
            raise ConfigError("%s: %r must contain non-empty strings" % (where, key))
        result.append(item.strip())
    return result


def _optional_nonempty_string(record: Dict[str, Any], key: str,
                              where: str) -> Optional[str]:
    value = record.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError("%s: %r must be a non-empty string" % (where, key))
    return value.strip()


def _optional_name(record: Dict[str, Any], key: str, where: str) -> Optional[str]:
    value = record.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not value.strip():
        raise ConfigError("%s: %r must be a non-empty string" % (where, key))
    value = value.strip()
    if not PROFILE_NAME_PATTERN.match(value):
        raise ConfigError("%s: %r is not a profile name" % (where, key))
    return value


def _profile_record(provider: Dict[str, Any], where: str) -> Dict[str, Any]:
    """Validate one profile, whatever schema version it was written in.

    A profile is the only unit this package acts on: a base URL, a model, the
    name of the credential's environment variable and the numbers that bound a
    run. The optional per-million prices are carried as ``None`` when they are
    absent rather than defaulted to zero, because "no price configured" and
    "this model is free" are different facts and only one of them is true.
    """
    allowed = {
        "base_url", "model", "wire_api", "api_key_env", "timeout_seconds",
        "max_context_chars", "summary_prefix_chars",
        "input_price_per_million", "output_price_per_million",
        "reasoning_effort_supported", "requires_api_key",
        "retry_max_attempts", "retry_backoff_ms", "fallback_max_attempts",
        "fallback_profile",
        "max_turn_tokens", "max_session_tokens",
        "tool_read_enabled", "tool_read_allow_paths",
        "tool_write_enabled", "tool_write_allow_paths",
        "tool_memory_search_enabled", "tool_memory_search_max_results",
        "tool_call_max_count", "tool_result_max_bytes", "max_payload_bytes",
        "model_context_window_tokens", "output_reserve_tokens",
        "safety_margin_tokens", "max_output_tokens_supported",
        "context_projection_enabled", "context_projection_max_bytes",
        "memory_recall_enabled", "memory_recall_store",
        "memory_recall_workspace_id", "memory_recall_max_results",
        "memory_recall_max_excerpt_bytes", "memory_recall_max_recall_tokens",
    }
    unknown = sorted(set(provider) - allowed)
    if unknown:
        raise ConfigError("%s: unknown profile field(s): %s" % (where, unknown))
    base_url = _require_string(provider, "base_url", where)
    if not _URL_PATTERN.match(base_url):
        raise ConfigError("%s: base_url must start with http:// or https://" % where)
    wire_api = provider.get("wire_api", "chat")
    if wire_api not in ("chat", "responses"):
        raise ConfigError("%s: wire_api must be chat or responses" % where)
    requires_api_key = _optional_bool(provider, "requires_api_key", where, True)
    if requires_api_key:
        api_key_env = _require_string(provider, "api_key_env", where)
        if not _ENV_VAR_PATTERN.match(api_key_env):
            raise ConfigError("%s: api_key_env must be an environment variable name" % where)
    else:
        api_key_env = str(provider.get("api_key_env") or "").strip()
        if api_key_env and not _ENV_VAR_PATTERN.match(api_key_env):
            raise ConfigError("%s: api_key_env must be an environment variable name" % where)
    memory_recall_enabled = _optional_bool(
        provider, "memory_recall_enabled", where, False)
    memory_recall_store = _optional_nonempty_string(
        provider, "memory_recall_store", where)
    memory_recall_workspace_id = _optional_nonempty_string(
        provider, "memory_recall_workspace_id", where)
    if memory_recall_enabled and (memory_recall_store is None
                                  or memory_recall_workspace_id is None):
        raise ConfigError(
            "%s: memory_recall_enabled requires memory_recall_store and "
            "memory_recall_workspace_id" % where)
    return {
        "base_url": base_url.rstrip("/"),
        "wire_api": wire_api,
        "model": _require_string(provider, "model", where),
        "api_key_env": api_key_env,
        "timeout_seconds": _optional_int(
            provider, "timeout_seconds", where,
            MIN_TIMEOUT_SECONDS, MAX_TIMEOUT_SECONDS, DEFAULT_TIMEOUT_SECONDS),
        "max_context_chars": _optional_int(
            provider, "max_context_chars", where,
            1, 10 ** 9, DEFAULT_MAX_CONTEXT_CHARS),
        "summary_prefix_chars": _optional_int(
            provider, "summary_prefix_chars", where,
            0, 4096, DEFAULT_SUMMARY_PREFIX_CHARS),
        "input_price_per_million": _optional_price(
            provider, "input_price_per_million", where),
        "output_price_per_million": _optional_price(
            provider, "output_price_per_million", where),
        "reasoning_effort_supported": _optional_bool(
            provider, "reasoning_effort_supported", where, False),
        "requires_api_key": requires_api_key,
        "retry_max_attempts": _optional_int(
            provider, "retry_max_attempts", where,
            1, MAX_ATTEMPTS, DEFAULT_RETRY_MAX_ATTEMPTS),
        "retry_backoff_ms": _optional_int(
            provider, "retry_backoff_ms", where,
            0, MAX_RETRY_BACKOFF_MS, DEFAULT_RETRY_BACKOFF_MS),
        "fallback_max_attempts": _optional_int(
            provider, "fallback_max_attempts", where,
            1, MAX_ATTEMPTS, DEFAULT_FALLBACK_MAX_ATTEMPTS),
        "fallback_profile": _optional_name(
            provider, "fallback_profile", where),
        "max_turn_tokens": _optional_int(
            provider, "max_turn_tokens", where,
            1, 10 ** 9, DEFAULT_MAX_TURN_TOKENS)
        if provider.get("max_turn_tokens") is not None
        else None,
        "max_session_tokens": _optional_int(
            provider, "max_session_tokens", where,
            1, 10 ** 9, DEFAULT_MAX_SESSION_TOKENS)
        if provider.get("max_session_tokens") is not None
        else None,
        "tool_read_enabled": _optional_bool(
            provider, "tool_read_enabled", where, False),
        "tool_read_allow_paths": _optional_string_list(
            provider, "tool_read_allow_paths", where),
        "tool_write_enabled": _optional_bool(
            provider, "tool_write_enabled", where, False),
        "tool_write_allow_paths": _optional_string_list(
            provider, "tool_write_allow_paths", where),
        "tool_memory_search_enabled": _optional_bool(
            provider, "tool_memory_search_enabled", where, False),
        "tool_memory_search_max_results": _optional_int(
            provider, "tool_memory_search_max_results", where,
            1, 100, 20),
        "tool_call_max_count": _optional_int(
            provider, "tool_call_max_count", where,
            1, 8, DEFAULT_TOOL_CALL_MAX_COUNT),
        "tool_result_max_bytes": _optional_int(
            provider, "tool_result_max_bytes", where,
            1, 1024 * 1024, DEFAULT_TOOL_RESULT_MAX_BYTES),
        "max_payload_bytes": _optional_int(
            provider, "max_payload_bytes", where,
            1, 16 * 1024 * 1024, 1024 * 1024),
        "model_context_window_tokens": _optional_int(
            provider, "model_context_window_tokens", where,
            1, 10 ** 9, None),
        "output_reserve_tokens": _optional_int(
            provider, "output_reserve_tokens", where,
            0, 10 ** 9, None),
        "safety_margin_tokens": _optional_int(
            provider, "safety_margin_tokens", where,
            0, 10 ** 9, None),
        "max_output_tokens_supported": _optional_bool(
            provider, "max_output_tokens_supported", where, False),
        "context_projection_enabled": _optional_bool(
            provider, "context_projection_enabled", where, False),
        "context_projection_max_bytes": _optional_int(
            provider, "context_projection_max_bytes", where,
            1, 10 ** 9, 65536),
        "memory_recall_enabled": memory_recall_enabled,
        "memory_recall_store": memory_recall_store,
        "memory_recall_workspace_id": memory_recall_workspace_id,
        "memory_recall_max_results": _optional_int(
            provider, "memory_recall_max_results", where, 1, 100, 20),
        "memory_recall_max_excerpt_bytes": _optional_int(
            provider, "memory_recall_max_excerpt_bytes", where,
            1, 1024 * 1024, 4096),
        "memory_recall_max_recall_tokens": _optional_int(
            provider, "memory_recall_max_recall_tokens", where,
            1, 10 ** 6, 1024),
    }


PROFILE_NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")
_PROFILE_FIELDS = {
    "base_url", "model", "wire_api", "api_key_env", "timeout_seconds",
    "max_context_chars", "summary_prefix_chars",
    "input_price_per_million", "output_price_per_million",
    "reasoning_effort_supported", "requires_api_key",
    "retry_max_attempts", "retry_backoff_ms", "fallback_max_attempts",
    "fallback_profile",
    "max_turn_tokens", "max_session_tokens",
    "model_context_window_tokens", "output_reserve_tokens",
    "safety_margin_tokens", "max_output_tokens_supported",
    "tool_read_enabled", "tool_read_allow_paths",
    "tool_write_enabled", "tool_write_allow_paths",
    "tool_memory_search_enabled", "tool_memory_search_max_results",
    "tool_call_max_count", "tool_result_max_bytes", "max_payload_bytes",
    "context_projection_enabled", "context_projection_max_bytes",
    "memory_recall_enabled", "memory_recall_store",
    "memory_recall_workspace_id", "memory_recall_max_results",
    "memory_recall_max_excerpt_bytes", "memory_recall_max_recall_tokens",
}


def _validate_fallbacks(profiles: Dict[str, Any]) -> None:
    for name, profile in profiles.items():
        if not isinstance(profile, dict):
            continue
        fallback = profile.get("fallback_profile")
        if fallback is None:
            continue
        if not isinstance(fallback, str) or not fallback.strip():
            raise ConfigError(
                "profile %r has invalid fallback_profile %r" % (name, fallback))
        if fallback not in profiles:
            raise ConfigError(
                "profile %r names unknown fallback_profile %r" % (name, fallback))
        if fallback == name:
            raise ConfigError(
                "profile %r cannot fall back to itself" % name)
        target = profiles[fallback]
        if isinstance(target, dict) and target.get("fallback_profile"):
            raise ConfigError(
                "fallback_profile chains are not supported: %s -> %s -> %s"
                % (name, fallback, target.get("fallback_profile")))


def _config_error_detail(exc: ConfigError) -> str:
    """Keep validation detail but omit the candidate's filesystem path."""
    return str(exc).split(": ", 1)[-1]


# Captured before fault-injection patches; unsupported hosts fail closed.
_SAFE_DIR_FD = all(operation in os.supports_dir_fd for operation in
                   (os.open, os.stat, os.unlink, os.mkdir, os.link, os.rename))
_UNSPECIFIED = object()


@dataclass(frozen=True)
class ConfigSnapshot:
    """Opaque, target-bound revision; never a normalized config projection."""

    path: str
    identity: Optional[tuple] = field(repr=False)
    digest: Optional[bytes] = field(repr=False)
    parent_identity: Optional[tuple] = field(repr=False)


def _safe_path(path: Path) -> Path:
    if (os.name != "posix" or not _SAFE_DIR_FD
            or not getattr(os, "O_NOFOLLOW", 0)
            or not getattr(os, "O_DIRECTORY", 0)):
        raise ConfigWriteError(
            "unsupported safe write", "safe config writes are unavailable on this platform",
            "use a platform with no-follow, directory-relative atomic file operations")
    path = Path(path)
    if ".." in path.parts or not path.name:
        raise ConfigWriteError(
            "unsafe config path", "config path must name a file without parent traversal",
            "choose a direct regular-file configuration path")
    path = Path(os.path.abspath(path))
    # macOS exposes these OS-owned aliases in cwd and tempfile paths. Resolve
    # just that root component, never an arbitrary user-controlled symlink.
    if sys.platform == "darwin" and path.parts[1] in ("tmp", "var", "etc"):
        root = Path("/") / path.parts[1]
        path = Path(os.path.realpath(root)).joinpath(*path.parts[2:])
    return path


def _inode(info):
    return info.st_dev, info.st_ino


def _identity(info):
    return (_inode(info), info.st_mode, info.st_nlink, info.st_size,
            info.st_mtime_ns, info.st_ctime_ns)


def _unsafe_target():
    return ConfigWriteError(
        "unsafe config path", "config target and its directories must not be links or special files",
        "choose a direct regular-file configuration path")


def _conflict():
    return ConfigWriteError(
        "config conflict", "configuration changed since it was read; draft was not saved",
        "read the selected configuration again before explicitly retrying")


def _write_failure(committed=False):
    if committed:
        return ConfigWriteError(
            "save outcome unknown", "save outcome unknown; configuration may have changed",
            "read and check the selected configuration before retrying or applying settings")
    return ConfigWriteError(
        "config write failed", "configuration could not be saved",
        "check the target and its permissions, then read it before explicitly retrying")


def _open_parent(path, create=False):
    """Pin every directory without following user-controlled links."""
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for part in path.parent.parts[1:]:
            try:
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            except FileNotFoundError:
                if not create:
                    os.close(fd)
                    return None
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
                child = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        return fd
    except OSError as exc:
        os.close(fd)
        if exc.errno in (errno.ENOTDIR, errno.ELOOP):
            raise _unsafe_target() from None
        raise


def _read_target(path, parent):
    parent_identity = _inode(os.fstat(parent)) if parent is not None else None
    missing = ConfigSnapshot(str(path), None, None, parent_identity)
    if parent is None:
        return None, missing
    try:
        info = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
    except FileNotFoundError:
        return None, missing
    if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise _unsafe_target()
    fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    try:
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or _identity(before) != _identity(info):
            raise _conflict()
        chunks = []
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            chunks.append(chunk)
        after = os.fstat(fd)
        current = os.stat(path.name, dir_fd=parent, follow_symlinks=False)
        if _identity(before) != _identity(after) or _identity(after) != _identity(current):
            raise _conflict()
    finally:
        os.close(fd)
    body = b"".join(chunks)
    return body, ConfigSnapshot(str(path), _identity(after), hashlib.sha256(body).digest(),
                                parent_identity)


def _decode_document(body, path):
    try:
        raw = json.loads(body.decode("utf-8"))
    except (UnicodeError, json.JSONDecodeError):
        raise ConfigWriteError(
            "config unavailable", "config is not valid UTF-8 JSON",
            "repair or recreate the configuration file") from None
    if not isinstance(raw, dict):
        raise ConfigWriteError(
            "config unavailable", "config must be an object",
            "repair or recreate the configuration file")
    if raw.get("schema_version") != CONFIG_SCHEMA_VERSION:
        raise ConfigWriteError(
            "schema 2 required", "profile writes require configuration schema 2",
            "create a schema 2 configuration before writing profiles")
    try:
        _normalize_config(raw, path)
    except ConfigError as exc:
        raise ConfigWriteError(
            "invalid config", _config_error_detail(exc),
            "repair the configuration before writing profiles") from None
    return raw


def read_config_snapshot(path: Path, *, expected=_UNSPECIFIED):
    """Return (validated raw schema-2 dict or None, opaque revision token).

    Reads never create a directory, lock or temporary file. A missing file is
    distinct from an invalid/legacy document; editing never implicitly migrates.
    Pass the token back as ``expected=token`` after merging into the raw dict.
    """
    path = _safe_path(path)
    parent = None
    try:
        parent = _open_parent(path)
        body, token = _read_target(path, parent)
        if expected is not _UNSPECIFIED:
            _check_snapshot(expected, token)
        return (_decode_document(body, path) if body is not None else None), token
    except OSError:
        raise ConfigWriteError(
            "config unavailable", "config cannot be read safely",
            "repair the path or its permissions") from None
    finally:
        if parent is not None:
            os.close(parent)


def read_config_revision(path: Path, expected) -> Dict[str, Any]:
    """Validate the exact admitted revision for activation, without writing.

    Compare identity/digest before decoding so a changed invalid file is also a
    conflict. Normalize only the bytes just read, never reread another revision.
    """
    raw, _ = read_config_snapshot(path, expected=expected)
    if raw is None:
        _require_document(None, path)
    return _normalize_config(raw, Path(path))


def _require_document(body, path):
    if body is None:
        raise ConfigWriteError(
            "config unavailable", "config file not found",
            "run pocketchat init to create one")
    return _decode_document(body, path)


def read_config_document(path: Path) -> Dict[str, Any]:
    """Read raw schema-2 fields; missing and legacy files remain refusals."""
    if sys.platform == "win32":
        return _windows_legacy_document(path)
    raw, _ = read_config_snapshot(path)
    if raw is None:
        _require_document(None, path)
    return raw


def _windows_legacy_document(path):
    """Keep the historical Windows profile reader, outside O1 transactions."""
    try:
        body = path.read_bytes()
    except FileNotFoundError:
        body = None
    except OSError:
        raise ConfigWriteError(
            "config unavailable", "config cannot be read",
            "repair the path or its permissions") from None
    return _require_document(body, path)


def _windows_legacy_profile(path, operation, name, payload=None):
    """Preserve Windows CLI behavior; never called by protected O1 APIs.

    This is the baseline validated temporary-file replacement, without POSIX
    no-follow, directory pinning, cooperating locks or revision guarantees.
    Missing capabilities on other platforms do not select this legacy path.
    """
    raw = _windows_legacy_document(path)
    if operation == "set":
        raw["profiles"][name] = _profile_payload(payload)
    else:
        if name not in raw["profiles"]:
            available = ", ".join(sorted(raw["profiles"]))
            raise ConfigWriteError(
                "unknown profile",
                "unknown profile: %s (available: %s)" % (name, available),
                "run pocketchat profile list to see available profiles")
        if operation == "use":
            raw["default_profile"] = name
        else:
            if raw.get("default_profile") == name:
                raise ConfigWriteError(
                    "default profile", "cannot remove the default profile: %s" % name,
                    "select another profile with pocketchat profile use first")
            del raw["profiles"][name]
    body, _ = _candidate(raw, path)
    mode = stat.S_IMODE(path.stat().st_mode)
    fd, temporary = tempfile.mkstemp(prefix=".%s." % path.name, dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(body)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, mode)
        os.replace(temporary, str(path))
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    return load_config(path)


@dataclass
class _ConfigTarget:
    path: Path
    parent: int
    lock_name: str
    lock_identity: tuple
    committed: bool = False
    commit_started: bool = False


@contextmanager
def _locked_target(path):
    """Save-only, per-target O_EXCL lock shared by all in-product writers.

    A busy or crash-left lock is refused, never stolen. After a crash, inspect
    the target read-only and confirm no writer remains before manually removing
    its sibling lock. No background jobs or automatic stale-lock deletion.
    """
    parent = None
    target = None
    lock_fd = None
    try:
        parent = _open_parent(path, create=True)
        lock_name = ".pocketchat-%s.lock" % hashlib.sha256(path.name.encode()).hexdigest()[:24]
        try:
            lock_fd = os.open(lock_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                              0o600, dir_fd=parent)
        except FileExistsError:
            raise ConfigWriteError(
                "config locked", "another configuration writer holds the target lock",
                "wait for that writer; after a crash, read the config and verify the writer "
                "has stopped before removing its sibling lock") from None
        target = _ConfigTarget(path, parent, lock_name, _inode(os.fstat(lock_fd)))
        yield target
    except ConfigWriteError as exc:
        if target is not None and target.committed and exc.code != "save outcome unknown":
            raise _write_failure(True) from None
        raise
    except KeyboardInterrupt:
        if target is not None and target.commit_started:
            raise _write_failure(True) from None
        raise
    except (OSError, NotImplementedError):
        raise _write_failure(target is not None and target.committed) from None
    finally:
        active_error = sys.exc_info()[0] is not None
        try:
            if target is not None:
                try:
                    current = os.stat(target.lock_name, dir_fd=parent, follow_symlinks=False)
                    if _inode(current) == target.lock_identity:
                        os.unlink(target.lock_name, dir_fd=parent)
                except FileNotFoundError:
                    pass
        except OSError:
            if not active_error:
                raise _write_failure(target.committed) from None
        finally:
            if lock_fd is not None:
                os.close(lock_fd)
            if parent is not None:
                os.close(parent)


def _check_snapshot(expected, current):
    if (not isinstance(expected, ConfigSnapshot) or expected.path != current.path
            or expected.identity != current.identity or expected.digest != current.digest
            or (expected.parent_identity is not None
                and expected.parent_identity != current.parent_identity)):
        raise _conflict()


def _candidate(payload, path):
    try:
        body = (json.dumps(payload, indent=2, ensure_ascii=False) + chr(10)).encode("utf-8")
        raw = json.loads(body.decode("utf-8"))
        if not isinstance(raw, dict) or raw.get("schema_version") != CONFIG_SCHEMA_VERSION:
            raise ConfigError("candidate: profile writes require configuration schema 2")
        normalized = _normalize_config(raw, path)
    except (ConfigError, TypeError, ValueError, UnicodeError) as exc:
        detail = _config_error_detail(exc) if isinstance(exc, ConfigError) else "invalid JSON document"
        raise ConfigWriteError(
            "invalid profile", detail, "correct the profile fields and try again") from None
    return body, normalized


def _check_location(target):
    parent = _open_parent(target.path)
    try:
        if parent is None or _inode(os.fstat(parent)) != _inode(os.fstat(target.parent)):
            raise _conflict()
        lock = os.stat(target.lock_name, dir_fd=target.parent, follow_symlinks=False)
        if _inode(lock) != target.lock_identity or not stat.S_ISREG(lock.st_mode):
            raise _conflict()
    finally:
        if parent is not None:
            os.close(parent)


def _save_locked(target, payload, expected):
    body, _ = _candidate(payload, target.path)
    temp_name = ".pocketchat-%s.tmp" % secrets.token_hex(16)
    fd = os.open(temp_name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                 0o600, dir_fd=target.parent)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(body)
            handle.flush()
            if expected.identity is not None:
                os.fchmod(handle.fileno(), stat.S_IMODE(expected.identity[1]))
            os.fsync(handle.fileno())
            candidate_identity = _inode(os.fstat(handle.fileno()))
        _check_location(target)
        _, current = _read_target(target.path, target.parent)
        _check_snapshot(expected, current)
        target.commit_started = True
        try:
            if expected.identity is None:
                # link is an atomic no-clobber publication of the complete file.
                os.link(temp_name, target.path.name, src_dir_fd=target.parent,
                        dst_dir_fd=target.parent, follow_symlinks=False)
            else:
                os.replace(temp_name, target.path.name, src_dir_fd=target.parent,
                           dst_dir_fd=target.parent)
        except FileExistsError:
            raise _conflict() from None
        except OSError:
            # An interrupted/failed commit syscall might have taken effect.
            try:
                _, after = _read_target(target.path, target.parent)
                _check_snapshot(expected, after)
            except (OSError, ConfigWriteError):
                raise _write_failure(True) from None
            raise
        target.committed = True
        if expected.identity is None:
            os.unlink(temp_name, dir_fd=target.parent)
        os.fsync(target.parent)
        _check_location(target)
        saved, revision = _read_target(target.path, target.parent)
        if (saved != body or revision.identity is None
                or revision.identity[0] != candidate_identity):
            raise _write_failure(True)
        # Return the validation of the exact bytes read back, never rewrite it.
        return _normalize_config(_decode_document(saved, target.path), target.path)
    finally:
        active_error = sys.exc_info()[0] is not None
        try:
            os.unlink(temp_name, dir_fd=target.parent)
        except FileNotFoundError:
            pass
        except OSError:
            if not active_error:
                raise _write_failure(target.committed) from None


def write_config_document(path: Path, payload: Dict[str, Any], *,
                          expected=_UNSPECIFIED) -> Dict[str, Any]:
    """Save raw fields and return a validated normalized runtime config.

    With ``expected``, refuse changed bytes, identity or a newly created file.
    Two-argument callers snapshot under the same lock. Initial creation is
    exclusive, existing mode is preserved, and success requires readback.

    Locks coordinate cooperating init/profile/setup writers. External editors
    need not honor them: identity/content are rechecked immediately before the
    atomic commit and checked after it, but an arbitrary editor can still race
    inside that final check/replace window. This is not filesystem compare-swap.
    """
    path = _safe_path(path)
    _candidate(payload, path)  # No filesystem artifacts for an invalid draft.
    with _locked_target(path) as target:
        body, current = _read_target(path, target.parent)
        if expected is not _UNSPECIFIED:
            _check_snapshot(expected, current)
        if body is not None:
            _decode_document(body, path)
        return _save_locked(target, payload, current)


def init_config(path: Path, force: bool = False) -> Dict[str, Any]:
    """Create the existing template exclusively; force explicitly replaces it.

    On protected hosts, force does not bypass locks, unsafe-target checks,
    stale-write checks, mode preservation or readback. Windows retains only
    the historical CLI initialization guarantees, outside O1 transactions.
    """
    if sys.platform == "win32":
        # Historical CLI initialization only. Setup never calls this entry.
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("w" if force else "x", encoding="utf-8") as handle:
                handle.write(CONFIG_TEMPLATE)
        except FileExistsError:
            raise ConfigWriteError(
                "config exists", "config already exists (use --force to overwrite)",
                "use --force only to explicitly replace the selected config") from None
        return load_config(path)
    path = _safe_path(path)
    payload = json.loads(CONFIG_TEMPLATE)
    _candidate(payload, path)
    with _locked_target(path) as target:
        body, token = _read_target(path, target.parent)
        if body is not None and not force:
            raise ConfigWriteError(
                "config exists", "config already exists (use --force to overwrite)",
                "use --force only to explicitly replace the selected config")
        return _save_locked(target, payload, token)


def _profile_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    unknown = sorted(set(payload) - _PROFILE_FIELDS)
    if unknown:
        raise ConfigWriteError(
            "invalid profile", "unknown profile field(s): %s" % unknown,
            "pass only non-secret profile fields")
    return {key: payload[key] for key in payload}


def _validated_profile_name(name: str) -> str:
    value = name.strip()
    if not PROFILE_NAME_PATTERN.match(value):
        raise ConfigWriteError(
            "invalid profile name",
            "profile name must start with an alphanumeric character and use "
            "at most 64 letters, numbers, dots, colons, underscores or hyphens",
            "choose a simpler profile name")
    return value


def upsert_profile(path: Path, name: str,
                   payload: Dict[str, Any]) -> Dict[str, Any]:
    """Create or replace one profile without changing the default."""
    name = _validated_profile_name(name)
    if sys.platform == "win32":
        return _windows_legacy_profile(path, "set", name, payload)
    path = _safe_path(path)
    with _locked_target(path) as target:
        body, token = _read_target(path, target.parent)
        raw = _require_document(body, path)
        raw["profiles"][name] = _profile_payload(payload)
        return _save_locked(target, raw, token)


def set_default_profile(path: Path, name: str) -> Dict[str, Any]:
    """Select an existing profile as the configuration default."""
    name = _validated_profile_name(name)
    if sys.platform == "win32":
        return _windows_legacy_profile(path, "use", name)
    path = _safe_path(path)
    with _locked_target(path) as target:
        body, token = _read_target(path, target.parent)
        raw = _require_document(body, path)
        if name not in raw["profiles"]:
            available = ", ".join(sorted(raw["profiles"]))
            raise ConfigWriteError(
                "unknown profile",
                "unknown profile: %s (available: %s)" % (name, available),
                "run pocketchat profile list to see available profiles")
        raw["default_profile"] = name
        return _save_locked(target, raw, token)


def remove_profile(path: Path, name: str) -> Dict[str, Any]:
    """Remove one non-default profile."""
    name = _validated_profile_name(name)
    if sys.platform == "win32":
        return _windows_legacy_profile(path, "remove", name)
    path = _safe_path(path)
    with _locked_target(path) as target:
        body, token = _read_target(path, target.parent)
        raw = _require_document(body, path)
        if name not in raw["profiles"]:
            available = ", ".join(sorted(raw["profiles"]))
            raise ConfigWriteError(
                "unknown profile",
                "unknown profile: %s (available: %s)" % (name, available),
                "run pocketchat profile list to see available profiles")
        if raw.get("default_profile") == name:
            raise ConfigWriteError(
                "default profile",
                "cannot remove the default profile: %s" % name,
                "select another profile with pocketchat profile use first")
        del raw["profiles"][name]
        return _save_locked(target, raw, token)


def load_config(path: Path) -> Dict[str, Any]:
    """Read and validate a configuration file. Unknown fields are rejected.

    Rejection is deliberate: a typo in a field name would otherwise look like a
    working provider choice while silently leaving the default in place.

    A v1 file names one ``provider``; a v2 file names a ``profiles`` map plus a
    ``default_profile``. Both are loaded into the same shape, because every
    consumer of this function already speaks that shape: the flat per-run keys
    alongside the ``profiles`` map it can select from. A v1 file therefore
    keeps working unchanged, gaining one profile derived from its own ``name``.
    """
    if not path.exists():
        raise ConfigError("config file not found: %s" % path)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ConfigError("%s: invalid JSON: %s" % (path, exc))
    return _normalize_config(raw, path)


def _normalize_config(raw: Any, path: Path) -> Dict[str, Any]:
    """Validate an in-memory document using the runtime's existing semantics."""
    if not isinstance(raw, dict):
        raise ConfigError("%s: expected a JSON object" % path)

    where = str(path)
    version = raw.get("schema_version")
    if version not in (LEGACY_SCHEMA_VERSION, CONFIG_SCHEMA_VERSION):
        raise ConfigError(
            "%s: schema_version must be %r or %r, got %r"
            % (where, LEGACY_SCHEMA_VERSION, CONFIG_SCHEMA_VERSION, version)
        )

    allowed = {"schema_version", "name", "provider", "system_prompt",
               "default_profile", "profiles"}
    # Which of the two provider-shaped fields is legal depends on the version.
    # Accepting both in either file would let a config that declares
    # `profiles` while also carrying a stale `provider` load the stale one and
    # ignore the map the operator edited -- the silent-wrong-value failure
    # this module rejects everywhere else.
    if version == CONFIG_SCHEMA_VERSION:
        allowed -= {"provider"}
    else:
        allowed -= {"default_profile", "profiles"}
    unknown = sorted(set(raw) - allowed)
    if unknown:
        raise ConfigError("%s: unknown field(s): %s" % (where, unknown))

    system_prompt = raw.get("system_prompt")
    if system_prompt is not None and not isinstance(system_prompt, str):
        raise ConfigError("%s: 'system_prompt' must be a string when present" % where)

    if version == CONFIG_SCHEMA_VERSION:
        profiles = raw.get("profiles")
        if not isinstance(profiles, dict) or not profiles:
            raise ConfigError("%s: 'profiles' must be a non-empty object" % where)
    else:
        provider = raw.get("provider")
        if not isinstance(provider, dict):
            raise ConfigError("%s: 'provider' must be an object" % where)
        # The v1 name becomes the profile name, so a migrated file keeps the
        # label the operator already recognises. A file with no name falls back
        # to the file's own stem, which is the same default `init` writes.
        profiles = {str(raw.get("name") or path.stem): provider}

    records: Dict[str, Dict[str, Any]] = {}
    for name in sorted(profiles):
        profile = profiles[name]
        if not isinstance(profile, dict):
            raise ConfigError("%s: profile %r must be an object" % (where, name))
        records[name] = _profile_record(profile, "%s: profile %r" % (where, name))

    _validate_fallbacks(records)

    default_profile = raw.get("default_profile")
    if version == CONFIG_SCHEMA_VERSION:
        if not isinstance(default_profile, str) or not default_profile.strip():
            raise ConfigError("%s: 'default_profile' must be a non-empty string" % where)
        default_profile = default_profile.strip()
        if default_profile not in records:
            raise ConfigError("%s: unknown default_profile: %s" % (where, default_profile))
    else:
        default_profile = next(iter(records))

    selected = records[default_profile]
    return {
        "name": str(raw.get("name") or path.stem),
        "schema_version": CONFIG_SCHEMA_VERSION,
        "default_profile": default_profile,
        "profiles": records,
        "base_url": selected["base_url"],
        "model": selected["model"],
        "api_key_env": selected["api_key_env"],
        "timeout_seconds": selected["timeout_seconds"],
        "max_context_chars": selected["max_context_chars"],
        "summary_prefix_chars": selected["summary_prefix_chars"],
        "retry_max_attempts": selected["retry_max_attempts"],
        "retry_backoff_ms": selected["retry_backoff_ms"],
        "fallback_max_attempts": selected["fallback_max_attempts"],
        "fallback_profile": selected["fallback_profile"],
        "max_turn_tokens": selected["max_turn_tokens"],
        "max_session_tokens": selected["max_session_tokens"],
        "tool_read_enabled": selected["tool_read_enabled"],
        "tool_read_allow_paths": selected["tool_read_allow_paths"],
        "tool_write_enabled": selected["tool_write_enabled"],
        "tool_write_allow_paths": selected["tool_write_allow_paths"],
        "tool_call_max_count": selected["tool_call_max_count"],
        "tool_result_max_bytes": selected["tool_result_max_bytes"],
        "max_payload_bytes": selected["max_payload_bytes"],
        "model_context_window_tokens": selected["model_context_window_tokens"],
        "output_reserve_tokens": selected["output_reserve_tokens"],
        "safety_margin_tokens": selected["safety_margin_tokens"],
        "max_output_tokens_supported": selected["max_output_tokens_supported"],
        "context_projection_enabled":
            selected["context_projection_enabled"],
        "context_projection_max_bytes":
            selected["context_projection_max_bytes"],
        "system_prompt": system_prompt or "",
    }


def requires_api_key(config: Dict[str, Any]) -> bool:
    """Whether a profile must resolve a credential before a run."""
    return config.get("requires_api_key", True) is not False


def load_api_key(config: Dict[str, Any]) -> Optional[str]:
    """Return the credential for a run, or None when it is not set.

    The caller decides what a missing credential means. The value is never
    written to a trace, a session file or stdout.
    """
    return os.environ.get(config["api_key_env"], "").strip() or None


def profile_config(config: Dict[str, Any],
                   name: Optional[str] = None) -> Dict[str, Any]:
    """Resolve one profile out of a loaded config into the shape a run uses.

    ``Session``, the provider and the CLI all read the flat per-run keys, so
    this returns exactly those keys -- the selected profile's own record plus
    the ``profile`` name and the config's ``system_prompt``. Selecting the
    default profile therefore produces the same dict the config already
    carried, which is what makes ``--profile`` a selection rather than a
    second configuration format.

    ``name`` is the profile to use, or ``None`` for the config's
    ``default_profile``. An unknown name is refused with the names that do
    exist, because "which profile did you mean" is the question the operator
    is about to ask and the config is the only place the answer lives.
    """
    profiles = config.get("profiles")
    if not isinstance(profiles, dict) or not profiles:
        raise ConfigError("config carries no profiles to select from")

    selected = name if name is not None else config.get("default_profile")
    if not isinstance(selected, str) or not selected.strip():
        raise ConfigError("no profile named, and the config has no default_profile")
    selected = selected.strip()
    if selected not in profiles:
        raise ConfigError(
            "unknown profile: %s (available: %s)"
            % (selected, ", ".join(sorted(profiles)))
        )

    record = profiles[selected]
    if not isinstance(record, dict):
        raise ConfigError("profile %r must be an object" % selected)
    # Re-running the same validation keeps this function usable on a dict that
    # never went through ``load_config`` -- a hand-built config, or a caller
    # that assembled one -- instead of trusting keys nobody checked. It is
    # idempotent on an already-valid record, so a loaded config is unchanged.
    merged = _profile_record(record, "profile %r" % selected)
    _validate_fallbacks(profiles)
    merged["profile"] = selected
    merged["system_prompt"] = config.get("system_prompt") or ""
    fallback_name = merged.get("fallback_profile")
    if fallback_name:
        fallback = _profile_record(
            profiles[fallback_name], "profile %r fallback" % selected)
        fallback["profile"] = fallback_name
        fallback["system_prompt"] = config.get("system_prompt") or ""
        merged["fallback_config"] = fallback
    return merged


CONFIG_TEMPLATE = json.dumps(
    {
        "schema_version": CONFIG_SCHEMA_VERSION,
        "name": "local-provider",
        "default_profile": "local",
        "system_prompt": "You are a concise assistant.",
        "profiles": {
            "local": {
                "base_url": "http://127.0.0.1:8123/v1",
                "model": "example-model",
                "api_key_env": "POCKETCHAT_API_KEY",
                "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "max_context_chars": DEFAULT_MAX_CONTEXT_CHARS,
                "summary_prefix_chars": DEFAULT_SUMMARY_PREFIX_CHARS,
                "input_price_per_million": None,
                "output_price_per_million": None,
                "retry_max_attempts": DEFAULT_RETRY_MAX_ATTEMPTS,
                "retry_backoff_ms": DEFAULT_RETRY_BACKOFF_MS,
                "fallback_max_attempts": DEFAULT_FALLBACK_MAX_ATTEMPTS,
            },
            "hosted": {
                "base_url": "https://example.invalid/v1",
                "model": "example-model",
                "api_key_env": "POCKETCHAT_HOSTED_KEY",
                "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
                "max_context_chars": DEFAULT_MAX_CONTEXT_CHARS,
                "summary_prefix_chars": DEFAULT_SUMMARY_PREFIX_CHARS,
                "input_price_per_million": None,
                "output_price_per_million": None,
                "retry_max_attempts": DEFAULT_RETRY_MAX_ATTEMPTS,
                "retry_backoff_ms": DEFAULT_RETRY_BACKOFF_MS,
                "fallback_max_attempts": DEFAULT_FALLBACK_MAX_ATTEMPTS,
            },
        },
    },
    indent=2,
    ensure_ascii=False,
) + "\n"
