# Release decision precedence for conflicting evidence

Use the first applicable rule in this local profile. Validate both inputs first. Unreadable or malformed evidence gives INVALID. A valid static BLOCK gives FIX_PACKAGE even with a clean preview. A different ZIP digest gives RETEST. Any same-build failure gives FIX_RUNTIME. A static REVIEW still requires INSPECT. Any unknown or missing check gives RETEST. Only a SMOKE_REQUIRED report and five matching passes give READY_FOR_REVIEW.

Inputs use lowercase 64-character hexadecimal digest strings. The five check names are embed, first_input, restart, phone and audio_after_gesture. Values are pass, fail or unknown. Keep test provenance separately. A review handoff is where a person verifies the host preview, rights to assets, disclosures and current competition rules. Never infer a public submission, acceptance or payment from this decision.
