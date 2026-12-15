---
phase: 08-yadro-sinhronizatsii-s-ad
reviewed: 2026-12-15T00:00:00Z
depth: standard
files_reviewed: 2
files_reviewed_list:
  - files/xvpn_ad_sync/panel.py
  - tests/unit/test_ad_sync_panel.py
findings:
  critical: 0
  warning: 3
  info: 2
  total: 5
  necessity: 0
status: issues_found
---

# Phase 08: Code Review Report (incremental, plan 08-08)

**Reviewed:** 2026-12-15
**Depth:** standard
**Files Reviewed:** 2
**Status:** issues_found

## Summary

The CR-01 fix is correct. `_NoRedirect.redirect_request` returns `None`, so `HTTPRedirectHandler.http_error_30x` returns `None`. The default error handler then raises `HTTPError`, which `_once` turns into a `PanelError` with the status code. `build_opener` swaps the stock `HTTPRedirectHandler` for the subclass instance, and the test confirms exactly one redirect handler is installed. The tests cover 301/302/303/307/308 across GET/POST/PATCH and assert that the sink receives zero requests. They also assert that the token and target are absent from the error text.

I found no Critical issues. There are three Warnings: two are residual token-exposure paths and one is a non-`PanelError` leak. One further Warning-level check, a fake sink that could hide a regression, was ruled out (see the end). Two Info items remain.

## Warnings

### WR-01: Environment proxies receive the Bearer token for plain-http loopback targets

**File:** `files/xvpn_ad_sync/panel.py:117`
**Issue:** `build_opener` always installs `ProxyHandler`, which reads `http_proxy`/`HTTP_PROXY` from the environment. For the allowed `http://127.0.0.1:3000` case, a set `http_proxy` without `no_proxy` covering loopback sends the request, including `Authorization: Bearer ...`, to the proxy. This is the same class of exposure as CR-01 (the token reaching a host other than the Panel), and it bypasses the loopback-only guard on plain http. It also makes the tests in `RedirectTest` and `_recording_server` environment-dependent: on a CI runner with `http_proxy` set, the requests to 127.0.0.1 go through the proxy and the tests fail or become meaningless.
**Fix:** Disable environment proxies explicitly.
```python
handlers = [urllib.request.ProxyHandler({}), _NoRedirect()]
```

### WR-02: Failure while reading an HTTPError body escapes as a raw exception

**File:** `files/xvpn_ad_sync/panel.py:136-141`
**Issue:** `exc.read()` inside the `HTTPError` handler is guarded only by `except (ValueError, AttributeError)`. A timeout, `http.client.IncompleteRead`, `ConnectionResetError` or `ssl.SSLError` while reading the error body propagates out of the handler as a raw exception. Sibling `except` clauses do not catch exceptions raised in another handler. The caller then sees a non-`PanelError`, the GET retry logic is skipped, and the chained traceback holds the `HTTPError`, which carries the request context. The "errors leak nothing" design assumes every failure becomes a `PanelError`.
**Fix:** Widen the guard to `except (ValueError, AttributeError, OSError, http.client.HTTPException)`, or read the body in a helper that returns `""` on any `Exception`.

### WR-03: `_is_loopback` accepts non-loopback and malformed 127.x strings

**File:** `files/xvpn_ad_sync/panel.py:44-49`
**Issue:** `str.isdigit()` accepts Unicode digits and does not range-check, so `127.999.1.1` or `127.٠.٠.١` count as loopback. These do not resolve to real addresses today. Even so, the plain-http guard is the only barrier before the token is sent in clear, and it should not rely on later resolution failing. `localhost` is trusted by name, so it follows `/etc/hosts` or the resolver.
**Fix:** Use `ipaddress`.
```python
import ipaddress
try:
    return ipaddress.ip_address(host).is_loopback
except ValueError:
    return host == "localhost"
```

## Info

### IN-01: Duplicate user ids across stream pages are silently overwritten

**File:** `files/xvpn_ad_sync/panel.py:238-240`
**Issue:** `users[user.id] = user` hides a Panel that returns the same id twice, for example because rows shift between cursor pages. Every other contract anomaly in this reader aborts, so this one is inconsistent.
**Fix:** Raise `_contract("users/stream returned user %s twice" % user.id)` when `user.id in users`.

### IN-02: Redundant int/str round trip in `update_user`

**File:** `files/xvpn_ad_sync/panel.py:267`
**Issue:** `int(self._id(user_id))` formats the id to a string and then parses it back. `_id` is only needed for validation here.
**Fix:** Call `self._id(user_id)` for its validation, then use `body = {"id": user_id}`.

## Checked and ruled out

The `_recording_server` sink returns 200 for any request, so a regression that follows a redirect would still be caught: `sink.requests` would be non-empty. The test for this is sound.

---

_Reviewed: 2026-12-15_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
