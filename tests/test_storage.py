"""s3:// paths. The fake client covers the logic; MotoTest runs the real boto3 against a mock S3."""
import contextlib
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from shipgate import storage
from shipgate.cli import main

EX = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "examples", "support_bot")

try:
    import boto3
    from moto import mock_aws
except ImportError:
    boto3 = None


class FakeS3:
    """The three calls Shipgate makes, over a dict. `broken` names a call that fails."""

    def __init__(self, broken=""):
        self.files, self.broken = {}, broken

    def _check(self, call):
        if call == self.broken:
            raise RuntimeError("AccessDenied")

    def get_object(self, Bucket, Key):
        self._check("get")
        return {"Body": io.BytesIO(self.files[Bucket, Key])}

    def put_object(self, Bucket, Key, Body, ContentType):
        self._check("put")
        self.files[Bucket, Key] = Body

    def get_paginator(self, _):
        self._check("list")
        return self

    def paginate(self, Bucket, Prefix, Delimiter):
        # One key per page, so a caller that reads only the first page is caught.
        for bucket, key in sorted(self.files):
            if bucket == Bucket and key.startswith(Prefix) and Delimiter not in key[len(Prefix):]:
                yield {"Contents": [{"Key": key}]}
        yield {}


def cli(*argv):
    """Returns (exit code, stdout, stderr)."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = main(list(argv))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


def gate(version, out, *extra):
    return cli("run", os.path.join(EX, "suite.json"), "--prompt", os.path.join(EX, "prompts", f"{version}.txt"),
               "--mock", os.path.join(EX, "mock", f"{version}.json"), "--trials", "5", "--out", out, *extra)


class PathTest(unittest.TestCase):
    def test_split(self):
        self.assertEqual(storage.split("s3://b/a/run.json"), ("b", "a/run.json"))
        self.assertEqual(storage.split("s3://b"), ("b", ""))
        for bad in ("s3://", "s3:///key", "runs/v1.json", "gs://b/k"):
            with self.subTest(bad), self.assertRaises(storage.StorageError):
                storage.split(bad)

    def test_join_ignores_a_trailing_slash(self):
        self.assertEqual(storage.join("s3://b/runs/", "v1.json"), storage.join("s3://b/runs", "v1.json"))


class RoundTrip:
    """Shared by the fake and the moto client."""

    def test_save_then_compare_then_history(self):
        with tempfile.TemporaryDirectory() as first, tempfile.TemporaryDirectory() as second:
            self.assertEqual(gate("v1", first, "--save-to", "s3://runs/bot/")[0], 1)
            code, out, _ = gate("v2", second, "--baseline", "s3://runs/bot/v1.json",
                                "--save-to", "s3://runs/bot")
            with open(os.path.join(second, "v2.json")) as f:
                local = json.load(f)
        self.assertEqual(code, 1)
        self.assertIn("2 regressed", out)
        self.assertEqual(json.loads(storage.read("s3://runs/bot/v2.json")), local)
        self.assertIn("<html", storage.read("s3://runs/bot/v2.html"))
        code, out, _ = cli("history", "s3://runs/bot")
        self.assertEqual(code, 0)
        self.assertIn("2 run(s)", out)
        self.assertLess(out.index("  v1 "), out.index("  v2 "))

    def test_missing_baseline_decides_nothing(self):
        with tempfile.TemporaryDirectory() as out:
            code, stdout, err = gate("v2", out, "--baseline", "s3://runs/bot/nope.json")
        self.assertEqual(code, 2)
        self.assertNotIn("verdict", stdout)
        self.assertIn("s3://runs/bot/nope.json", err)


class FakeClientTest(RoundTrip, unittest.TestCase):
    def setUp(self):
        self.s3 = FakeS3()
        patch = mock.patch.object(storage, "_client", lambda: self.s3)
        patch.start()
        self.addCleanup(patch.stop)

    def test_failed_upload_never_exits_zero(self):
        self.s3.broken = "put"
        with tempfile.TemporaryDirectory() as out:
            ships = gate("v2", out, "--min-pass", "0.5", "--save-to", "s3://runs/bot")
            blocked = gate("v2", out, "--save-to", "s3://runs/bot")
        self.assertIn("SHIP", ships[1])
        self.assertEqual((ships[0], blocked[0]), (2, 1))
        self.assertIn("cannot write", ships[2])

    def test_empty_ci_paths_cannot_silently_disable_comparison_or_upload(self):
        for option in ("--baseline", "--save-to"):
            with self.subTest(option), tempfile.TemporaryDirectory() as out:
                code, stdout, err = gate("v2", out, "--min-pass", "0.5", option, "")
                self.assertEqual((code, stdout, os.listdir(out)), (2, "", []))
                self.assertIn(option, err)

    def test_bad_save_address_stops_before_the_run(self):
        with tempfile.TemporaryDirectory() as out:
            code, stdout, _ = gate("v1", out, "--save-to", "gs://bucket")
            self.assertEqual((code, stdout, os.listdir(out)), (2, "", []))

    def test_history_reports_a_failed_read(self):
        with tempfile.TemporaryDirectory() as out:
            gate("v1", out, "--save-to", "s3://runs/bot")
        for call in ("get", "list"):
            self.s3.broken = call
            with self.subTest(call):
                self.assertEqual(cli("history", "s3://runs/bot")[0], 2)

    def test_folder_listing_skips_reports_subfolders_and_lookalikes(self):
        for key in ("bot/a.json", "bot/a.html", "bot/old/b.json", "bot-2/c.json"):
            self.s3.files["runs", key] = b"{}"
        self.assertEqual(storage.list_json("s3://runs/bot"), ["s3://runs/bot/a.json"])


@unittest.skipIf(boto3 is None, "needs boto3 and moto")
class MotoTest(RoundTrip, unittest.TestCase):
    def setUp(self):
        env = mock.patch.dict(os.environ, {"AWS_ACCESS_KEY_ID": "test", "AWS_SECRET_ACCESS_KEY": "test",
                                           "AWS_DEFAULT_REGION": "us-east-1"})
        env.start()
        self.addCleanup(env.stop)
        aws = mock_aws()
        aws.start()
        self.addCleanup(aws.stop)
        boto3.client("s3").create_bucket(Bucket="runs")


class NoBoto3Test(unittest.TestCase):
    def test_message_says_what_to_install(self):
        with mock.patch.dict("sys.modules", {"boto3": None}), self.assertRaises(storage.StorageError) as e:
            storage.read("s3://b/k.json")
        self.assertIn("shipgate[aws]", str(e.exception))


if __name__ == "__main__":
    unittest.main()
