# ZIP entry missing or duplicate

For a self-contained game ZIP, check the central directory before trusting a working developer preview. A folder called game/index.html is a nested page. Repack the contents so there is exactly one root index.html with this spelling. ENTRY_MISSING covers an uppercase Index.html too. Two exact copies can disagree about the first frame. Rebuild from a clean staging folder for DUPLICATE_PATH. BAD_ZIP needs a readable ZIP. Preserve the source tree separately.

Example: a browser opened preview/index.html successfully. The candidate ZIP contains only preview/index.html. Respond FIX_PACKAGE even when the matching test sheet reports five passes. Save a new report after repacking. Single-file direct HTML uploads are outside this ZIP profile.

Reference: https://itch.io/docs/creators/html5
