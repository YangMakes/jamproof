"""Check a local itch.io game ZIP without extracting, executing or fetching.

The profile checks the central directory and direct references in root index.html.
It does not trace external JS, CSS or nested pages. SMOKE_REQUIRED is not a pass.
"""

import argparse
import hashlib
import json
import re
import stat
import sys
import zipfile
import zlib
from collections import Counter
from html.parser import HTMLParser
from urllib.parse import unquote, urlsplit

# Conservative local interpretation of https://itch.io/docs/creators/html5
MAX_FILES = 1000
MAX_NAME = 240
MAX_FILE = 200_000_000
MAX_TOTAL = 500_000_000
# Local inspection budgets, not upload limits.
MIB = 1 << 20
MAX_ENTRY = 4 * MIB
MAX_RATIO = 200
ENTRY = "index.html"
BLOCKERS = frozenset({
    "BAD_ZIP", "ENTRY_MISSING", "DUPLICATE_PATH", "LIMIT_EXCEEDED",
    "ROOT_PATH", "CASE_MISMATCH", "MISSING_ASSET",
})
REVIEWS = frozenset({
    "UNREADABLE_ENTRY", "SUSPICIOUS_RATIO", "AMBIGUOUS_PATH",
    "REMOTE_ASSET", "DYNAMIC_PATH",
})


class Report:
    """Retain up to five examples per code, even on repetitive pages."""

    def __init__(self):
        self.findings = []
        self.counts = Counter()

    def add(self, code, detail):
        if code not in BLOCKERS | REVIEWS:
            raise ValueError(code)
        self.counts[code] += 1
        if self.counts[code] <= 5:
            self.findings.append({"code": code, "detail": detail[:400]})

    def result(self, digest):
        status = "SMOKE_REQUIRED"
        if self.counts.keys() & BLOCKERS:
            status = "BLOCK"
        elif self.counts:
            status = "REVIEW"
        return {"status": status, "sha256": digest, "findings": self.findings}


# Ordinary CSS urls and quoted imports. Skip CSS comments and string content.
_CSS = re.compile(
    r"""/\*.*?\*/|(?:\burl\(\s*|@import\s+)(?:"([^"]*)"|'([^']*)'|([^)"'\s]+))"""
    r"""|"[^"]*"|'[^']*'""", re.I | re.S
)
# Heuristic, not a JS parser. A possible runtime load calls for manual review.
_LOAD = re.compile(
    r"""\b(?:fetch|import|importScripts|new\s+(?:Audio|Worker))\s*\(\s*"""
    r"""|\.(?:src|srcset|href|poster)\s*=(?!=)\s*"""
    r"""|\.setAttribute\s*\(\s*['"](?:src|href|poster|srcset)['"]\s*,\s*"""
)
_DATA_CONST = re.compile(r"""\bconst\s+([\w$]+)\s*=\s*["']data:""", re.I)
_SOURCE_TAGS = {"script", "img", "input", "audio", "video", "source", "track", "embed", "iframe"}
_LINK_RELS = {"stylesheet", "icon", "preload", "modulepreload", "manifest", "apple-touch-icon"}


def srcset_urls(value):
    """Scan URL tokens before width/density descriptors, keeping data commas."""
    i = 0
    while i < len(value):
        if value[i].isspace() or value[i] == ",":
            i += 1
            continue
        start = i
        while i < len(value) and not value[i].isspace():
            i += 1
        token = value[start:i]
        yield token.rstrip(",")
        if not token.endswith(","):
            while i < len(value) and value[i] != ",":
                i += 1


class Page(HTMLParser):
    def __init__(self, report):
        super().__init__()
        self.report = report
        self.urls = []
        self.base = None

    def reference(self, value):
        if value.startswith("#") or value[:5].lower() == "data:":
            return
        if len(self.urls) >= 4096:
            raise ValueError("Too many references")
        self.urls.append((self.getpos()[0], value))

    def css(self, text):
        for match in _CSS.finditer(text):
            if match.lastindex:
                self.reference(match.group(match.lastindex))

    def handle_starttag(self, tag, attrs):
        attrs = {key: (value or "").strip() for key, value in attrs}
        if tag == "base" and "href" in attrs and self.base is None:
            self.base = attrs["href"]
        if tag in _SOURCE_TAGS and "src" in attrs:
            self.reference(attrs["src"])
        if tag in {"img", "source"}:
            for url in srcset_urls(attrs.get("srcset", "")):
                self.reference(url)
        if tag == "link" and set(attrs.get("rel", "").lower().split()) & _LINK_RELS:
            if "href" in attrs:
                self.reference(attrs["href"])
        if tag in {"image", "use"}:
            for key in ("href", "xlink:href"):
                if key in attrs:
                    self.reference(attrs[key])
        if tag == "video" and "poster" in attrs:
            self.reference(attrs["poster"])
        if tag == "object" and "data" in attrs:
            self.reference(attrs["data"])
        if "style" in attrs:
            self.css(attrs["style"])
        for name, value in attrs.items():
            if name.startswith("on"):
                self.script(value)
            if name in {":src", "v-bind:src", "[src]", "data-src", "srcdoc"}:
                self.report.add("DYNAMIC_PATH", f"Line {self.getpos()[0]}: inspect {name} at runtime")

    def handle_data(self, data):
        if self.cdata_elem == "style":
            self.css(data)
        elif self.cdata_elem == "script":
            self.script(data)

    def script(self, text):
        constants = set(_DATA_CONST.findall(text))
        for match in _LOAD.finditer(text):
            arg = text[match.end():match.end()+256]
            if re.match(r"""["']data:""", arg, re.I):
                continue
            var = re.match(r"([\w$]+)\s*[,);]", arg)
            if var and var[1] in constants:
                continue
            self.report.add("DYNAMIC_PATH", f"Inline script near line {self.getpos()[0]} may load resources")
            return


def check_url(report, raw, line, files, folded):
    # Avoid copying signed query parameters into a shareable report.
    display = raw.partition("?")[0].partition("#")[0]
    ref = f"Line {line}: {display[:250]!r}"
    if not raw or any(x in raw for x in ("${", "{{", "<%", "{%", "var(")):
        report.add("DYNAMIC_PATH", ref)
        return
    try:
        url = urlsplit(raw)
        if url.scheme in {"https", "http"} or raw.startswith("//"):
            report.add("REMOTE_ASSET", f"Line {line}: external resource requires a network host")
            return
        if url.scheme == "file":
            report.add("ROOT_PATH", f"Line {line}: local file URL cannot resolve on the game host")
            return
        if url.scheme:
            report.add("DYNAMIC_PATH", f"Line {line}: non-package URL scheme")
            return
        if not url.path:  # Query-only links target this document.
            return
        if re.search(r"%2f|%5c", url.path, re.I):
            report.add("AMBIGUOUS_PATH", f"{ref} contains an encoded separator")
            return
        path = unquote(url.path, errors="strict")
    except ValueError:
        report.add("AMBIGUOUS_PATH", f"Line {line}: URL cannot be decoded")
        return

    if path.startswith("/"):
        report.add("ROOT_PATH", f"{ref} starts at the host root")
        return
    if "\\" in path or "//" in path or "\0" in path:
        report.add("AMBIGUOUS_PATH", ref)
        return
    parts = []
    for part in path.split("/"):
        if part == "..":
            if not parts:
                report.add("ROOT_PATH", f"{ref} leaves the package root")
                return
            parts.pop()
        elif part not in ("", "."):
            parts.append(part)
    name = "/".join(parts)
    if path.split("/")[-1] in {"", ".", ".."}:
        report.add("MISSING_ASSET", f"{ref} points at a directory")
    elif name not in files:
        candidate = folded.get(name.casefold())
        if candidate:
            report.add("CASE_MISMATCH", f"{ref} differs from {candidate!r}")
        else:
            report.add("MISSING_ASSET", f"{ref} has no ZIP member")


def inspect_members(z, report):
    files, folded, seen = {}, {}, set()
    total = count = 0
    skip_entry = False
    for info in z.infolist():
        name = info.filename
        if not name:
            report.add("BAD_ZIP", "Empty member name")
            return
        key = name.rstrip("/")
        if key in seen:
            report.add("DUPLICATE_PATH", f"Repeated ZIP path: {name[:240]!r}")
        seen.add(key)
        if (info.orig_filename != name or "\\" in name or
                any(p in {"", ".", ".."} for p in key.split("/")) or
                (not name.isascii() and not info.flag_bits & 0x800)):
            report.add("AMBIGUOUS_PATH", f"Non-portable ZIP path: {name[:240]!r}")
        if info.is_dir():
            continue
        count += 1
        total += info.file_size
        if count > MAX_FILES or total > MAX_TOTAL:
            report.add("LIMIT_EXCEEDED", f"Over {MAX_FILES} files or {MAX_TOTAL} unpacked bytes")
            return
        if len(name) > MAX_NAME or info.file_size > MAX_FILE:
            report.add("LIMIT_EXCEEDED", f"{name[:240]!r}: {len(name)} characters, {info.file_size} bytes")
        if stat.S_ISLNK(info.external_attr >> 16) or info.flag_bits & 1:
            report.add("UNREADABLE_ENTRY", f"Link or encrypted member: {name[:240]!r}")
            skip_entry |= name == ENTRY
        if info.file_size >= MIB and info.file_size >= MAX_RATIO * info.compress_size:
            report.add("SUSPICIOUS_RATIO", f"{name[:240]!r}: {info.compress_size} to {info.file_size} bytes")
            skip_entry |= name == ENTRY
        other = folded.setdefault(name.casefold(), name)
        if other != name:
            report.add("AMBIGUOUS_PATH", f"Case collision: {other[:180]!r} and {name[:180]!r}")
        files[name] = info

    if ENTRY not in files:
        report.add("ENTRY_MISSING", "Expected index.html directly at the ZIP root, with exact case")
        return
    if skip_entry or report.counts.keys() & BLOCKERS:
        return
    entry = files[ENTRY]
    if (entry.file_size > MAX_ENTRY or entry.compress_size > MAX_ENTRY + 65536 or
            entry.compress_type not in {zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED}):
        report.add("UNREADABLE_ENTRY", "Only stored/deflated index.html up to 4 MiB is inspected")
        return
    with z.open(entry) as stream:
        data = stream.read(MAX_ENTRY + 1)
    if len(data) != entry.file_size:
        report.add("BAD_ZIP", "Entry length does not match ZIP metadata")
        return
    try:
        text = data.decode("utf-8-sig")
        if not text.strip() or "\0" in text:
            report.add("UNREADABLE_ENTRY", "Blank or non-text index.html")
            return
        page = Page(report)
        page.feed(text)
        page.close()
    except (ValueError, AssertionError, OverflowError):
        report.add("UNREADABLE_ENTRY", "Could not fully inspect index.html as bounded UTF-8 HTML")
        return
    if page.base and page.base != "./":
        report.add("DYNAMIC_PATH", "A base URL changes resolution. Inspect relative references manually")
        return
    for line, value in page.urls:
        check_url(report, value, line, files, folded)


def inspect_zip(path):
    report = Report()
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for chunk in iter(lambda: source.read(MIB), b""):
            digest.update(chunk)
        source.seek(0)
        try:
            with zipfile.ZipFile(source) as archive:
                inspect_members(archive, report)
        except (zipfile.BadZipFile, EOFError, zlib.error, UnicodeError, ValueError, OverflowError):
            report.add("BAD_ZIP", "Invalid ZIP directory or damaged index.html")
        except RuntimeError:
            report.add("UNREADABLE_ENTRY", "Unsupported ZIP feature")
    return report.result(digest.hexdigest())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", help="Local HTML5 game ZIP file")
    args = parser.parse_args(argv)
    try:
        result = inspect_zip(args.archive)
    except OSError as exc:
        parser.error(str(exc))
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
