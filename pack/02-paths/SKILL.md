# Case mismatch on a local asset

Use the URL as the browser sees it from the entry page, then compare decoded relative names with the archive, including every capital letter. A case-insensitive development volume can hide a broken release. Example: sprites/Fox%20Red.png?rev=2#idle refers to sprites/Fox Red.png. The file sprites/fox Red.png gives CASE_MISMATCH. An absent file gives MISSING_ASSET. Change the reference or rename the asset, rebuild and check again. Keep query strings out of public reports.

A leading slash in /sprites/Fox.png can resolve outside the host's per-build directory. ROOT_PATH requires a relative path. A data URL has no companion file. Case variants, a base tag and other ambiguous paths can need inspection. Nested stylesheets and imported scripts can fetch more files than this scan sees.

Reference: https://itch.io/docs/creators/html5
