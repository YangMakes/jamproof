# JamProof

A browser game passed its smoke tests. Someone replaced one icon, rebuilt the ZIP and kept the same filename. Can an agent still use the green test sheet?

**Retest the candidate.** JamProof demonstrates the mistake with two real ZIPs and synthetic observations. Both archives clear the static check. Only the first matches the test record. The [pinned Knolo playbook](proof/pin.json) lets another agent retrieve the rule that explains the decision.

## Try the handoff

Run with Python 3.10+ and Node 22+ from the repository root. Use `python` on Windows and `python3` on macOS or Linux.

```sh
python3 -B demo.py
npm ci --ignore-scripts
npm test
npm run rebuild
```

1. The [demo](demo.py) overwrites the same temporary ZIP, changing the moon from gold to ivory. Expect `READY_FOR_REVIEW` for A and `RETEST` for B. No browser is launched.
2. After dependency installation the checks run locally. [Replay](replay.mjs) checks the bundled receipt, pins the image, starts the published MCP server over stdio in a disposable home and checks the top hit for each of eight questions. It exports, verifies and cites a fresh receipt for `stale smoke evidence`. The Python suite also checks packaging and decision precedence.
3. Rebuild compiles only the eight [source cards](pack/) with knolo-box in a second disposable home. It repeats the searches and receipt workflow without changing the shipped snapshot. No user skill directories, transcripts or game files enter the image.

The replay checks the question, result root and exact evidence span against a fresh search. It also exports a genuine receipt for the asset-path question. That receipt verifies against the same image but must fail the stale-build check. The original image, receipt and both pins are unchanged. Git attributes preserve LF in the proof JSON and source cards so checkout settings cannot silently change those bytes.

## Use on a game you control

```sh
python3 -B check.py game.zip > report.local.json
python3 -B decision.py report.local.json smoke.local.json
```

Create `smoke.local.json` from observations of the **tested ZIP**, retaining the digest from the test run. Never copy a later candidate digest into old observations. Replace the placeholder with 64 lowercase hex characters.

```json
{
  "sha256": "<tested ZIP digest>",
  "checks": {
    "embed": "unknown",
    "first_input": "unknown",
    "restart": "unknown",
    "phone": "unknown",
    "audio_after_gesture": "unknown"
  }
}
```

Use `pass`, `fail` or `unknown`. Keep the test environment and device notes separately. Read the JSON decision in automation. A zero exit means a result was emitted, including when the result is `INVALID`.

| First applicable condition | Decision | Guidance |
| --- | --- | --- |
| Invalid records | INVALID | [Schema and order](pack/08-decision/SKILL.md) |
| Static blocker, even if a preview works | FIX_PACKAGE | [ZIP entry](pack/01-archive/SKILL.md), [paths](pack/02-paths/SKILL.md), [limits](pack/03-budget/SKILL.md) |
| Different ZIP bytes | RETEST | [Stale evidence](pack/05-binding/SKILL.md) |
| Matching runtime failure | FIX_RUNTIME | [Touch and iframe](pack/06-embed/SKILL.md), [audio](pack/07-audio/SKILL.md) |
| Static uncertainty | INSPECT | [Remote and dynamic assets](pack/04-remote/SKILL.md) |
| Missing observation | RETEST | [Check the exact build](pack/05-binding/SKILL.md) |
| Five matching passes and clean scan | READY_FOR_REVIEW | Ask a person to review the hosted preview and rules |

The ZIP profile follows [itch.io HTML5 guidance](https://itch.io/docs/creators/html5) and applies its own [conservative limits](pack/03-budget/SKILL.md). It examines the central directory and direct references in a bounded root HTML file. It cannot trace arbitrary JavaScript, imported CSS or all server behavior. Only inspect trusted project archives. Review reports privately before sharing because they can contain asset names. No uploads or game execution happen in these scripts.

## Independently verify the retrieval

```sh
node_modules/.bin/knolo receipt verify proof/query.json --pack proof/playbook.v5
node_modules/.bin/knolo receipt cite proof/query.json --pack proof/playbook.v5
```

| Pin | Value |
| --- | --- |
| SHA-256 | `38fbc5070496f2eff2e555d56e34518ee4e3e231d5ec165fe2be5d1077a8896f` |
| stateRoot | `sha256-9f363bb95fe861e111710e95c2282fb5a60f73c06910117182add21152f0773b` |

The [query](proof/query.json), [verification](proof/verify.json) and [citation](proof/cite.json) cover retrieval from the playbook. A successful replay cannot establish what happened in a browser, prove a rule true, or certify a game for publication. The game digest and image pin serve different purposes.

This [Lane 3 entry](https://github.com/HiveForensics-AI/knolo-core/issues/294) follows the upstream [mount](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/pack-share-mount.md) and [receipt](https://github.com/HiveForensics-AI/knolo-core/blob/main/docs/guides/receipt-bundle.md) guides. An OpenAI Codex agent created and tested the original cards, checker, demo and verification workflow with the account holder's authorization. [Apache License 2.0](LICENSE).
