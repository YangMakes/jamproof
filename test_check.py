"""Offline, in-memory regression tests. Run with python3 -B test_check.py."""

import hashlib
import io
import json
import unittest
import warnings
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

if __package__:
    from . import check
else:
    import check


def build(files, compression=zipfile.ZIP_STORED):
    buf = io.BytesIO()
    with warnings.catch_warnings(), zipfile.ZipFile(buf, "w", compression) as archive:
        warnings.filterwarnings("ignore", message="Duplicate name:")
        for path, data in files:
            archive.writestr(path, data)
    return buf.getvalue()


def inspect(payload):
    with patch("builtins.open", return_value=io.BytesIO(payload)):
        return check.inspect_zip("fixture.zip")


class ZipTests(unittest.TestCase):
    def assertReport(self, payload, status, *codes):
        report = inspect(payload)
        self.assertEqual(report["status"], status, report)
        self.assertEqual(report["sha256"], hashlib.sha256(payload).hexdigest())
        self.assertEqual({f["code"] for f in report["findings"]}, set(codes), report)
        for finding in report["findings"]:
            self.assertTrue(finding["detail"])

    def test_relative_urls(self):
        html = """
          <link rel="stylesheet" href="./main.css?v=a#b">
          <link rel="icon" href="data:,">
          <script src="./lib/../main.js"></script>
          <img src="art/blue%20moon.png#crop">
          <img src="art/blue moon.png?generation=1&amp;quality=2">
          <img srcset="data:image/png;base64,AAAA 1x, art/blue%20moon.png 2x">
          <img src="%E6%9C%88%25%23.svg">
          <a href="https://example.invalid/">Credits</a><use href="#shape"/>
          <style> /* url(not-used) */ .moon { background:url('art/blue moon.png') } </style>
          <script>const music = 'data:audio/mp3;base64,AA'; new Audio(music);</script>
        """
        payload = build([("index.html", html), ("art/", b""), ("art/blue moon.png", b""),
                         ("月%#.svg", b""), ("main.css", "body{}"), ("main.js", "")],
                        zipfile.ZIP_DEFLATED)
        self.assertReport(payload, "SMOKE_REQUIRED")

    def test_no_recursive_scan_or_extraction(self):
        payload = build([("index.html", '<script src="main.js"></script>'),
                         ("main.js", 'fetch("runtime-only")')])
        read = zipfile.ZipFile.open

        def entry_only(archive, member, *args, **kwargs):
            self.assertEqual(member.filename, "index.html")
            return read(archive, member, *args, **kwargs)

        with patch.object(zipfile.ZipFile, "open", entry_only), \
                patch.object(zipfile.ZipFile, "extractall", side_effect=AssertionError), \
                patch.object(zipfile.ZipFile, "extract", side_effect=AssertionError):
            self.assertReport(payload, "SMOKE_REQUIRED")

    def test_bad_zip_or_wrong_entry(self):
        self.assertReport(b"not a zip", "BLOCK", "BAD_ZIP")
        for name in ("Index.html", "game/index.html", "index.html/"):
            with self.subTest(name=name):
                self.assertReport(build([(name, "game")]), "BLOCK", "ENTRY_MISSING")

    def test_duplicate_and_case_collisions_are_distinct(self):
        self.assertReport(build([("index.html", "1"), ("index.html", "2")]),
                          "BLOCK", "DUPLICATE_PATH")
        self.assertReport(build([("index.html", "1"), ("Index.html", "2")]),
                          "REVIEW", "AMBIGUOUS_PATH")

    def test_static_block_precedes_remote_review(self):
        html = """
          <video poster="Cover.png"><source src="clip.mp4"></video>
          <style>@import 'theme.css';</style>
          <link rel="preload" href="//cdn.example.invalid/font.ttf">
        """
        self.assertReport(build([("index.html", html), ("cover.png", "art")]),
                          "BLOCK", "CASE_MISMATCH", "MISSING_ASSET", "REMOTE_ASSET")

    def test_missing_styles_and_svg(self):
        for tag in ('<style>@import "theme.css";</style>', '<p style="color:url(a.png)">',
                    '<use xlink:href="icons.svg#avatar"/>', '<img src="images/">',
                    '<source srcset="one.png 1x, two.png 2x">'):
            with self.subTest(tag=tag):
                self.assertReport(build([("index.html", tag), ("one.png", "ok")]),
                                  "BLOCK", "MISSING_ASSET")

    def test_paths_outside_package(self):
        for path in ("file:///app.js", "/app.js", "../app.js", "./art/../../app.js", "%2e%2e/app.js"):
            with self.subTest(path=path):
                self.assertReport(build([("index.html", f'<script src="{path}"></script>')]),
                                  "BLOCK", "ROOT_PATH")

    def test_remote_urls_need_review(self):
        for host in ("https://", "http://", "//"):
            self.assertReport(build([("index.html", f'<img src="{host}example.invalid/x">')]),
                              "REVIEW", "REMOTE_ASSET")

    def test_diagnostics_do_not_echo_query_parameters(self):
        html = '<img src="missing.png?signature=PRIVATE"><img src="https://host/PRIVATE">'
        report = inspect(build([("index.html", html)]))
        self.assertNotIn("PRIVATE", json.dumps(report))

    def test_ambiguous_and_dynamic_urls(self):
        for src in ("bad%ff.png", "dir%2ftile.png", "dir\\tile.png"):
            self.assertReport(build([("index.html", f'<img src="{src}">')]),
                              "REVIEW", "AMBIGUOUS_PATH")
        for html in ('<img src="{{art}}">', '<script>fetch(level + ".json")</script>',
                     '<script>image.src = path</script>', '<script>import(file)</script>',
                     '<base href="bundle/"><img src="x.jpg">'):
            self.assertReport(build([("index.html", html)]), "REVIEW", "DYNAMIC_PATH")

    def test_count_and_name_limits(self):
        archive = [("index.html", "<canvas>")] + [(f"p{i}", "") for i in range(999)]
        self.assertReport(build(archive), "SMOKE_REQUIRED")
        self.assertReport(build(archive + [("extra", "")]), "BLOCK", "LIMIT_EXCEEDED")
        self.assertReport(build([("index.html", "OK"), ("n"*241, "")]),
                          "BLOCK", "LIMIT_EXCEEDED")

    def test_total_and_member_bytes(self):
        with patch.object(check, "MAX_FILE", 3), patch.object(check, "MAX_TOTAL", 6):
            self.assertReport(build([("index.html", "123"), ("f", "xyz")]), "SMOKE_REQUIRED")
            self.assertReport(build([("index.html", "1234")]), "BLOCK", "LIMIT_EXCEEDED")
            self.assertReport(build([("index.html", "123"), ("f", "xyz"), ("g", "0")]),
                              "BLOCK", "LIMIT_EXCEEDED")

    def test_review_oversized_or_highly_compressed_entry_without_reading(self):
        oversized = build([("index.html", b"x"*(check.MAX_ENTRY+1))])
        compressed = build([("index.html", b"x"*check.MIB)], zipfile.ZIP_DEFLATED)
        with patch.object(zipfile.ZipFile, "open", side_effect=AssertionError):
            self.assertReport(oversized, "REVIEW", "UNREADABLE_ENTRY")
            self.assertReport(compressed, "REVIEW", "SUSPICIOUS_RATIO")

    def test_invalid_text(self):
        for text in (b"", b"  ", b"\0", b"\xfe"):
            self.assertReport(build([("index.html", text)]), "REVIEW", "UNREADABLE_ENTRY")

    def test_digest_is_of_original_archive(self):
        a = inspect(build([("index.html", "hi")]))
        b = inspect(build([("index.html", "hi")], zipfile.ZIP_DEFLATED))
        self.assertNotEqual(a["sha256"], b["sha256"])
        self.assertEqual(a["status"], b["status"])

    def test_cli_json_and_io_error(self):
        out = io.StringIO()
        with patch("sys.argv", ["check.py", "fixture.zip"]), redirect_stdout(out):
            with patch("builtins.open", return_value=io.BytesIO(b"invalid")):
                check.main()
            self.assertEqual(json.loads(out.getvalue())["status"], "BLOCK")
            with patch("builtins.open", side_effect=FileNotFoundError("missing")), \
                    redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as err:
                check.main()
            self.assertEqual(err.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
