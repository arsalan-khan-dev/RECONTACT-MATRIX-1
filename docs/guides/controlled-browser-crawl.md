# Controlled browser crawl

The bounded Playwright crawler is implemented for the built-in
`http://controlled-fixture:8081` service, but is not connected to the dispatched
controlled-local run. Dispatched runs currently use two fixed GET requests and do
not launch a browser.

If invoked independently, the browser follows at most one same-origin link (two pages total). It permits
only `GET` document requests to the fixture's fixed `/web/config` and
`/api/openapi.json` paths, blocks redirects, scripts, downloads, subresources,
forms, and external links, and verifies that fixture DNS resolves only to stable
private addresses. Its standalone crawl allows at most two requests, with a
minimum one-second interval between them, a per-page 64 KiB response limit, a
12-second browser launch timeout, and a 20-second crawl time budget.

The standalone crawler returns visited paths, sanitized titles, and response
statuses, plus informational fixture-only observations. It is not currently
persisted by the controlled-local run workflow. Page bodies, cookies, headers,
and other page content are not persisted. These observations are not claims
about a live target.
