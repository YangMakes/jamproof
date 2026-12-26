"""Match a static package report with smoke checks for the same ZIP.

Run python3 decision.py REPORT.json EVIDENCE.json or call decide(report, evidence).
READY_FOR_REVIEW only recommends a human review. This tool cannot verify the
origin of either input, submit a game, or determine an award.
"""

import argparse
import json
import re


CHECKS = ("embed", "first_input", "restart", "phone", "audio_after_gesture")
STATUSES = ("BLOCK", "REVIEW", "SMOKE_REQUIRED")


def _result(decision, reason):
    return {"decision": decision, "reason": reason}


def _has_digest(record):
    digest = record.get("sha256") if isinstance(record, dict) else None
    return isinstance(digest, str) and re.fullmatch(r"[0-9a-f]{64}", digest) is not None


def _valid_report(report):
    if not _has_digest(report) or report.get("status") not in STATUSES:
        return False
    findings = report.get("findings")
    if not isinstance(findings, list):
        return False
    if bool(findings) != (report["status"] != "SMOKE_REQUIRED"):
        return False
    for item in findings:
        if not isinstance(item, dict):
            return False
        for field in ("code", "detail"):
            if not isinstance(item.get(field), str) or not item[field].strip():
                return False
    return True


def _valid_evidence(evidence):
    if not _has_digest(evidence) or not isinstance(evidence.get("offline", False), bool):
        return False
    checks = evidence.get("checks")
    return isinstance(checks, dict) and all(
        name in CHECKS and value in ("pass", "fail", "unknown")
        for name, value in checks.items()
    )


def decide(report, evidence):
    """Return the first applicable decision, validating both inputs first."""
    if not _valid_report(report):
        return _result("INVALID", "Check the report digest, status and findings.")
    if not _valid_evidence(evidence):
        return _result("INVALID", "Check the evidence digest, checks and optional offline flag.")
    if report["status"] == "BLOCK":
        return _result("FIX_PACKAGE", "Resolve the blocking package findings and scan the new ZIP.")
    if report["sha256"] != evidence["sha256"]:
        return _result("RETEST", "The smoke checks belong to a different ZIP. Test the scanned build.")

    checks = evidence["checks"]
    failed = [name for name in CHECKS if checks.get(name) == "fail"]
    if failed:
        return _result("FIX_RUNTIME", f"Fix the failing checks ({', '.join(failed)}) and test again.")
    if report["status"] == "REVIEW":
        return _result("INSPECT", "Inspect the static findings before proceeding.")
    pending = [name for name in CHECKS if checks.get(name, "unknown") == "unknown"]
    if pending:
        return _result("RETEST", f"Complete the missing smoke checks ({', '.join(pending)}).")
    return _result("READY_FOR_REVIEW", "All five checks passed for this ZIP. Request human review.")


def _unique_object(pairs):
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError("Duplicate JSON key")
        obj[key] = value
    return obj


def _reject_constant(value):
    raise ValueError(f"Invalid JSON literal {value}")


def _read(path):
    with open(path, encoding="utf-8") as stream:
        return json.load(stream, object_pairs_hook=_unique_object, parse_constant=_reject_constant)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", metavar="REPORT.json")
    parser.add_argument("evidence", metavar="EVIDENCE.json")
    args = parser.parse_args(argv)
    try:
        result = decide(_read(args.report), _read(args.evidence))
    except (OSError, ValueError, RecursionError):
        result = _result("INVALID", "Supply two readable UTF-8 JSON files with unique keys.")
    print(json.dumps(result))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
