# Linzido Solutions - Security Recommendations

**Date:** 2026-12-17
**Review basis:** Non-invasive local/source-boundary assessment only
**Live target requests:** None

## Purpose

This document provides defensive hardening recommendations for Linzido Solutions without claiming that a live control is absent or present. Items marked **Recommendation** require implementation review or a separately authorized live observation.

## Immediate Governance Recommendations

### 1. Correct scope hostname alignment

**Status:** Confirmed governance issue

Ensure the active scope allowlist contains `www.linzidosolutions.com` exactly, matching `LINZIDO-AUTH-001` and the registered target URL.

Preserve:

- Allowed path prefixes
- Excluded paths
- Request rate limit
- Scan intensity
- Expiry date
- Authorization approval controls
- Maker-checker review

Do not add wildcard hostnames or unrelated domains.

### 2. Re-pin Linzo12 to a corrected scope

**Status:** Implementation gap

The active assessment may remain pinned to the earlier scope version. A newly approved scope version alone does not necessarily re-pin an existing approved assessment.

Recommended flow:

1. Create a new scope draft with only the hostname changed.
2. Obtain independent Admin approval and activation.
3. Create or reconfigure the assessment so it references the corrected scope version.
4. Run only after separate operator authorization and reviewed worker/egress controls.

## Application Security Recommendations

### 3. HTTPS and Transport Security

**Status:** Verify with source or live TLS observation

- Enforce HTTPS at every public entry point.
- Redirect HTTP to HTTPS only if redirects are within the approved security scope.
- Enable HSTS only after all subdomains/content dependencies are compatible.
- Avoid mixed-content resources.
- Set a documented TLS baseline and certificate renewal process.

### 4. Security Headers

**Status:** Verify before implementation

Recommended baseline headers:

- `Content-Security-Policy`
- `Strict-Transport-Security`
- `X-Content-Type-Options: nosniff`
- `Referrer-Policy`
- `Permissions-Policy`
- `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, and `Cross-Origin-Embedder-Policy` if compatible with application behavior

Each header should be tested against actual application dependencies and third-party integrations.

### 5. Content Security Policy

**Status:** Source/CSP response review required

- Prefer nonce or hash-based script policies.
- Avoid `unsafe-inline` and `unsafe-eval` unless a documented compatibility issue requires it.
- Restrict `script-src`, `style-src`, `img-src`, `font-src`, `connect-src`, and `frame-src` to needed origins.
- Add `frame-ancestors 'none'` or an explicitly approved allowlist.
- Add CSP reporting through an authenticated, controlled collector if operationally useful.

### 6. Authentication and Session Security

**Status:** Source review required

- Use secure password hashing and account abuse controls.
- Require secure cookie attributes: `Secure`, `HttpOnly`, and an appropriate `SameSite` value.
- Rotate session identifiers after authentication and privilege changes.
- Invalidate sessions on logout and password reset.
- Use short-lived sessions or refresh-token separation where appropriate.
- Apply rate limiting and lockout/slowdown controls with abuse monitoring.

Do not perform credential testing against the live site.

### 7. Authorization and Access Control

**Status:** Source review required

- Apply authorization server-side for every sensitive route and object.
- Verify ownership and tenant/workspace boundaries for all resource IDs.
- Deny by default.
- Separate read, write, administrative and review permissions.
- Log denied authorization attempts without exposing secrets or customer data.

### 8. Input Validation and Output Encoding

**Status:** Source review required

- Validate request shape and field lengths in framework validation layers.
- Use allowlists for enums, identifiers and file types.
- Encode dynamic output for the correct context: HTML, JavaScript, URL or CSS.
- Avoid direct HTML from user content.
- Reject malformed JSON and unexpected fields where strict schemas are appropriate.

### 9. API and CSRF Protections

**Status:** Source review required

- Require authentication and authorization for state-changing API routes.
- Use CSRF protections for cookie-authenticated browser mutations.
- Prefer explicit CORS allowlists instead of wildcard origins.
- Do not enable credentialed CORS broadly.
- Validate `Origin` and `Referer` only where they complement server-side authorization.

### 10. SQL and Database Safety

**Status:** Source review required

- Use parameterized queries or ORM bound parameters.
- Reject unsafe dynamic identifiers and table/column concatenation.
- Apply least-privilege database roles.
- Encrypt sensitive values at rest where required.
- Avoid stack traces or SQL details in API responses.
- Back up and test restoration in approved, isolated infrastructure.

### 11. XSS and Client-Side Security

**Status:** Source review required

- Review rendering of user-controlled strings and URL parameters.
- Sanitize rich-text output with a maintained library and strict allowlists.
- Audit third-party scripts and event handlers.
- Verify CSP compatibility after deployment.
- Add regression tests for stored, reflected and DOM-based injection patterns.

### 12. Secrets and Configuration

**Status:** Source review required

- Keep secrets outside source control and public environment bundles.
- Reject public placeholder or example secrets.
- Review CI/CD variables, deployment environment files and hosting dashboard settings.
- Rotate exposed credentials if a public artifact shows them.
- Restrict access to production environment variables and logs.
- Verify JavaScript bundles do not embed server secrets or private API keys.

### 13. Error Handling and Logging

**Status:** Source review required

- Return generic client-facing errors.
- Log detailed errors only in protected server-side systems.
- Redact credentials, tokens, customer data and sensitive headers.
- Correlate logs by sanitized request/correlation IDs.
- Establish alerting for repeated authorization failures and abnormal traffic.

### 14. Dependencies

**Status:** Local dependency audit or lockfile access required

- Run lockfile-based dependency audits for frontend and backend packages.
- Apply maintained, security-reviewed versions.
- Remove unused packages and scripts.
- Pin or constrain transitive dependencies.
- Verify package integrity and CI/CD provenance.
- Schedule recurring vulnerability checks and dependency-owner review.

### 15. Deployment and Infrastructure

**Status:** Source/deployment review required

- Minimize public ports and management interfaces.
- Restrict origin access to approved CDN/WAF paths.
- Keep staging and production settings separate.
- Disable directory listing and debug modes in production.
- Configure certificate renewal and monitoring.
- Ensure backups, logs and secret stores use least privilege.
- Document rollback and incident-response procedures.

## Priority Order

### P0 - Before Live Assessment

- Confirm scope hostname and authorization alignment.
- Obtain source or separately approved live observation access.
- Confirm there is no worker/effectively enabled external egress until authorized.

### P1 - If Source Is Available

- Authentication/session review
- Authorization and API route review
- SQL/ORM and input validation review
- CSRF/XSS/CORS/cookie review
- Secrets and deployment review

### P2 - If Live Read-Only Observation Is Approved

- TLS and certificate baseline
- Public headers and CSP
- Redirect behavior
- Public configuration indicators
- Technology/version disclosure

## Verification and Sign-Off

No Linzido live request was made for this report. Any recommendation must be verified in source, deployment, or a separately authorized read-only live observation before it is classified as a confirmed finding.
