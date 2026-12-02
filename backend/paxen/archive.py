"""Raw feed archive: every TfL response, gzip-compressed, outside the database.

The database keeps a lean, sampled copy for training; this archive keeps everything, so ground-truth
inference can be rebuilt from the originals if we ever find another bug.

PAXEN_ARCHIVE_URL:
  ""                       disabled
  file:///data/archive     local folder (e.g. a Railway volume)
  s3://bucket/prefix       S3-compatible storage (Cloudflare R2, AWS S3, Backblaze B2...). Credentials from
                           AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY; for R2 also set AWS_ENDPOINT_URL to
                           https://<account-id>.r2.cloudflarestorage.com
Objects: raw/<source>/<YYYY-MM-DD>/<HH>/<name>-<HHMMSS>.json.gz (UTC)
"""
from __future__ import annotations

import gzip
import logging
import os
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse

from .timeutil import aware

log = logging.getLogger("paxen.archive")


def object_key(source: str, name: str, when: datetime) -> str:
    from datetime import timezone

    t = aware(when).astimezone(timezone.utc)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_")[:80]
    return f"raw/{source}/{t:%Y-%m-%d}/{t:%H}/{safe}-{t:%H%M%S}.json.gz"


class LocalArchive:
    def __init__(self, root: str):
        self.root = Path(root)

    def put(self, key: str, data: bytes) -> str:
        path = self.root / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return f"file://{path}"

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        return self.put(key, data)

    def get_bytes(self, key: str) -> bytes:
        return (self.root / key).read_bytes()

    def list_keys(self, prefix: str) -> list[str]:
        base = self.root / prefix
        if not base.exists():
            return []
        return sorted(str(p.relative_to(self.root)) for p in base.rglob("*") if p.is_file())

    def exists(self, key: str) -> bool:
        return (self.root / key).is_file()

    def list_dirs(self, prefix: str) -> list[str]:
        """The folders directly under prefix, as prefixes ending in "/"."""
        base = self.root / prefix
        return sorted(f"{prefix.rstrip('/')}/{p.name}/" for p in base.iterdir() if p.is_dir()) if base.is_dir() else []

    def delete_keys(self, keys: list[str]) -> int:
        n = 0
        for key in keys:
            path = self.root / key
            if path.is_file():
                path.unlink()
                n += 1
        return n


class S3Archive:
    def __init__(self, bucket: str, prefix: str, client=None):
        if client is None:
            import boto3  # optional dependency, only needed for s3:// archives

            client = boto3.client("s3", endpoint_url=os.getenv("AWS_ENDPOINT_URL") or None,
                                  region_name=os.getenv("AWS_REGION", "auto"))
        self.client, self.bucket, self.prefix = client, bucket, prefix.strip("/")

    def put(self, key: str, data: bytes) -> str:
        full = f"{self.prefix}/{key}" if self.prefix else key
        self.client.put_object(Bucket=self.bucket, Key=full, Body=data, ContentType="application/json",
                               ContentEncoding="gzip")
        return f"s3://{self.bucket}/{full}"

    def put_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """A file stored as it is (not a gzip-encoded JSON response like put())."""
        full = f"{self.prefix}/{key}" if self.prefix else key
        self.client.put_object(Bucket=self.bucket, Key=full, Body=data, ContentType=content_type)
        return f"s3://{self.bucket}/{full}"

    def get_bytes(self, key: str) -> bytes:
        full = f"{self.prefix}/{key}" if self.prefix else key
        return self.client.get_object(Bucket=self.bucket, Key=full)["Body"].read()

    def list_keys(self, prefix: str) -> list[str]:
        """Every key under prefix (relative to this archive's prefix), sorted."""
        full = f"{self.prefix}/{prefix}" if self.prefix else prefix
        keys, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": full, **({"ContinuationToken": token} if token else {})}
            page = self.client.list_objects_v2(**kw)
            keys += [o["Key"][len(self.prefix) + 1:] if self.prefix else o["Key"] for o in page.get("Contents", [])]
            if not page.get("IsTruncated"):
                return sorted(keys)
            token = page.get("NextContinuationToken")

    def list_dirs(self, prefix: str) -> list[str]:
        """The folders directly under prefix (relative to this archive's prefix), as prefixes ending in "/"."""
        full = f"{self.prefix}/{prefix}" if self.prefix else prefix
        out, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": full, "Delimiter": "/", **({"ContinuationToken": token} if token else {})}
            page = self.client.list_objects_v2(**kw)
            out += [p["Prefix"][len(self.prefix) + 1:] if self.prefix else p["Prefix"]
                    for p in page.get("CommonPrefixes", [])]
            if not page.get("IsTruncated"):
                return sorted(out)
            token = page.get("NextContinuationToken")

    def exists(self, key: str) -> bool:
        full = f"{self.prefix}/{key}" if self.prefix else key
        try:
            self.client.head_object(Bucket=self.bucket, Key=full)
            return True
        except Exception as e:
            if getattr(e, "response", {}).get("Error", {}).get("Code") in ("404", "NoSuchKey", "NotFound"):
                return False
            raise

    def delete_keys(self, keys: list[str]) -> int:
        """Delete these keys (relative to this archive's prefix), a thousand per request."""
        n = 0
        for i in range(0, len(keys), 1000):
            objs = [{"Key": f"{self.prefix}/{k}" if self.prefix else k} for k in keys[i:i + 1000]]
            res = self.client.delete_objects(Bucket=self.bucket, Delete={"Objects": objs, "Quiet": True})
            n += len(objs) - len(res.get("Errors", []))
        return n


@lru_cache(maxsize=1)
def get_archive():
    url = os.getenv("PAXEN_ARCHIVE_URL", "").strip()
    if not url:
        return None
    u = urlparse(url)
    if u.scheme == "file":
        return LocalArchive(u.path)
    if u.scheme == "s3":
        return S3Archive(u.netloc, u.path)
    raise ValueError(f"Unsupported PAXEN_ARCHIVE_URL scheme: {u.scheme}")


_warned: set[str] = set()
# What this process last saw, for /v1/health (via the worker's status note): proof that writes are succeeding.
status: dict = {"last_ok_at": None, "last_error": None, "last_error_at": None, "writes": 0, "failures": 0}


def _warn_once(msg: str) -> None:
    if msg not in _warned:
        _warned.add(msg)
        log.error(msg)


def archive_raw(source: str, name: str, when: datetime, raw: str | bytes, archive=None) -> str | None:
    """Compress and store one raw response. Never raises: a storage outage must not stop recording."""
    if archive is None:
        try:
            archive = get_archive()
        except Exception as e:  # misconfigured PAXEN_ARCHIVE_URL / AWS_* settings: keep recording, say why
            _warn_once(f"archive disabled: {e}. Check PAXEN_ARCHIVE_URL and AWS_ENDPOINT_URL.")
            return None
    if archive is None or not raw:
        return None
    try:
        data = raw if isinstance(raw, bytes) else raw.encode()
        key = archive.put(object_key(source, name, when), gzip.compress(data, compresslevel=6))
        status.update(last_ok_at=aware(when).isoformat(), writes=status["writes"] + 1)
        return key
    except Exception as e:
        log.warning("archive write failed (%s): %s", name, e)
        status.update(last_error=type(e).__name__, last_error_at=aware(when).isoformat(),
                      failures=status["failures"] + 1)
        return None
