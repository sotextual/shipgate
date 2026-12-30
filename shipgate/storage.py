"""Read and write runs in Amazon S3, so a baseline outlives the CI machine that made it.

Any run path may be `s3://bucket/key`. Credentials come from the usual AWS places (a role in CI, a
profile on a laptop), never from Shipgate's own flags. boto3 is imported only when an s3:// path is
used, so local runs still need no dependencies.
"""
from __future__ import annotations

from typing import Any, List, Optional, Tuple

SCHEME = "s3://"


class StorageError(Exception):
    """An S3 read or write that did not happen, with a message meant for a person."""


def is_s3(path: str) -> bool:
    return path.startswith(SCHEME)


def split(url: str) -> Tuple[str, str]:
    """'s3://bucket/a/b.json' -> ('bucket', 'a/b.json')."""
    bucket, _, key = url[len(SCHEME):].partition("/")
    if not is_s3(url) or not bucket:
        raise StorageError(f"{url} is not an s3://bucket/path address")
    return bucket, key


def join(url: str, name: str) -> str:
    return url.rstrip("/") + "/" + name


def _client() -> Any:
    try:
        import boto3
    except ImportError:
        raise StorageError('s3:// paths need boto3: pip install "shipgate[aws]"') from None
    try:
        return boto3.client("s3")
    except Exception as e:  # a missing profile or region raises here, not on the first call
        raise StorageError(f"cannot set up AWS: {e}") from None


def read(url: str, client: Optional[Any] = None) -> str:
    bucket, key = split(url)
    if not key:
        raise StorageError(f"{url} names a bucket, not a file")
    client = client or _client()
    try:
        return client.get_object(Bucket=bucket, Key=key)["Body"].read().decode("utf-8")
    except Exception as e:  # botocore builds its exception classes at run time
        raise StorageError(f"cannot read {url}: {e}") from None


def write(url: str, text: str, content_type: str, client: Optional[Any] = None) -> None:
    bucket, key = split(url)
    client = client or _client()
    try:
        client.put_object(Bucket=bucket, Key=key, Body=text.encode("utf-8"), ContentType=content_type)
    except Exception as e:
        raise StorageError(f"cannot write {url}: {e}") from None


def list_json(url: str, client: Optional[Any] = None) -> List[str]:
    """Every .json file directly under a prefix, like a directory listing."""
    bucket, key = split(url)
    prefix = key.rstrip("/") + "/" if key.strip("/") else ""
    client = client or _client()
    try:
        pages = client.get_paginator("list_objects_v2").paginate(
            Bucket=bucket, Prefix=prefix, Delimiter="/")
        keys = [o["Key"] for page in pages for o in page.get("Contents", [])]
    except Exception as e:
        raise StorageError(f"cannot list {url}: {e}") from None
    return [f"{SCHEME}{bucket}/{k}" for k in keys if k.endswith(".json")]
