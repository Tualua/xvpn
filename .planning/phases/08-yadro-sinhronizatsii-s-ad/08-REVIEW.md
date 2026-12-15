---
phase: 08-yadro-sinhronizatsii-s-ad
reviewed: 2026-12-15T00:00:00Z
depth: standard
files_reviewed: 25
files_reviewed_list:
  - files/xvpn_ad_sync/__init__.py
  - files/xvpn_ad_sync/__main__.py
  - files/xvpn_ad_sync/cli.py
  - files/xvpn_ad_sync/config.py
  - files/xvpn_ad_sync/directory.py
  - files/xvpn_ad_sync/model.py
  - files/xvpn_ad_sync/names.py
  - files/xvpn_ad_sync/panel.py
  - files/xvpn_ad_sync/profiles.py
  - files/xvpn_ad_sync/reconcile.py
  - files/xvpn_ad_sync/report.py
  - files/xvpn_ad_sync/rules.py
  - files/xvpn_ad_sync/runner.py
  - tests/unit/fake_ldap.py
  - tests/unit/fake_panel.py
  - tests/unit/test_ad_sync_cli.py
  - tests/unit/test_ad_sync_config.py
  - tests/unit/test_ad_sync_directory.py
  - tests/unit/test_ad_sync_names.py
  - tests/unit/test_ad_sync_panel.py
  - tests/unit/test_ad_sync_profiles.py
  - tests/unit/test_ad_sync_reconcile.py
  - tests/unit/test_ad_sync_runner.py
  - tests/unit/test_ad_sync_scenarios.py
  - tests/unit/test_ad_sync_tracer.py
findings:
  critical: 1
  warning: 2
  info: 2
  total: 5
status: issues_found
---

# Phase 8: Code Review Report

**Reviewed:** 2026-12-15
**Depth:** standard
**Files Reviewed:** 25
**Status:** issues_found

## Summary

The core is sound. Fail-closed reads hold: paging, range reads, unreadable members and empty VPN groups all abort before any write. Ownership checks (tag plus strict marker, duplicate GUIDs, foreign markers) hold. Deletes are limited to DISABLED records with `off=` that have expired. Write ordering is crash-safe. No secret reaches reports or exceptions. The 229 unit tests pass.

Two defects were reproduced:
- The Panel client leaks the bearer token on HTTP redirects.
- A non-numeric entry in an existing profile `user` list crashes the profile step after the user writes.

## Critical Issues

### CR-01: API token is forwarded on HTTP redirects (bypasses the plain-http guard)

**File:** `files/xvpn_ad_sync/panel.py:638-640`
**Issue:** `urllib.request.urlopen` follows 301/302/303/307/308 redirects for GET and copies all request headers, including `Authorization: Bearer <token>`, to the redirect target.
- I reproduced this: a loopback server answering 302 to another host received `Authorization: Bearer SECRET`.
- The constructor refuses plain http to non-loopback hosts (`panel.py:620`). A redirect from `http://127.0.0.1` or from an https URL to `http://other-host/...` bypasses that guard.
- A misconfigured proxy (an http-to-https or host-canonicalising redirect) or a hostile response therefore sends the token, which has `users:*` and `config-profiles:write`, in cleartext to an arbitrary host.
- This breaks the "no token leakage" requirement.

**Fix:** Disable redirects by using an opener with a handler that never follows them, and treat 3xx as a `PanelError`:
```python
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None

handlers = [_NoRedirect()]
if self._context is not None:
    handlers.append(urllib.request.HTTPSHandler(context=self._context))
opener = urllib.request.build_opener(*handlers)
with opener.open(request, timeout=self.timeout) as resp: ...
```
The 3xx then surfaces as `HTTPError` and is handled by the existing branch.

## Warnings

### WR-01: Non-numeric entry in an existing profile `user` list crashes the profile step mid-apply

**File:** `files/xvpn_ad_sync/profiles.py:402-403` (also `_ids`, lines 328-332)
**Issue:** `profile_changes` sorts `old` ids with `key=int`. `old` comes from the current Panel config, which an admin may have edited.
- I reproduced this: a rule `xvpn-lan:a` with `user: ["abc"]` raises `ValueError: invalid literal for int()`.
- `lan_rules.invariant_problems` reports this as "non-numeric user entry", but it runs after the crash, so it never gets a chance.
- In apply mode this happens after all user writes. The run ends with "unexpected error: ValueError" (exit 1). No report is produced, even though users were already created, deleted or disabled. The operator loses the outcome of those writes, and every later run fails the same way.

**Fix:** Do not sort the current side with `int`. Use a tolerant key, for example `key=lambda s: (not s.isdigit(), int(s) if s.isdigit() else 0, s)`. Or catch `ValueError` for the old ids and report the profile as `blocked` with a problem text. At minimum, wrap `_profile_step` in the runner so a failure there still returns a `RunResult` with `exit_class="write_errors"` and the already-executed outcomes.

### WR-02: A malformed AD entry aborts the whole run as an anonymous "unexpected error"

**File:** `files/xvpn_ad_sync/directory.py:230-242`, `files/xvpn_ad_sync/names.py:75-79`
**Issue:** `_to_user` raises `ValueError` for a bad `objectGUID` length. It can also raise on a non-integer `userAccountControl` or `accountExpires` (`names._as_int`).
- `collect` does not catch it, so one bad entry in the whole directory gives exit 1 with only "unexpected error: ValueError". There is no SAFE-01 stage "ad" message and no entry identification.
- This fails closed, so it is safe. The operator gets no actionable diagnostic, and the `--json` abort report is not produced.

**Fix:** In `collect` and `_expand`, wrap `_to_user` and raise `SyncAbort("ad", "entry %s has an unparsable objectGUID/userAccountControl/accountExpires" % dn)`.

## Info

### IN-01: `secret_file_warnings` is dead code, so the secret-file mode check never runs

**File:** `files/xvpn_ad_sync/config.py:182-191`
**Issue:** The function is defined but never called outside tests (`cli.py` and `runner.py` do not use it). A world-readable bind-password or token file therefore goes unreported.
**Fix:** Call it in `cli.main` after `load_config` and print the warnings to stderr, or remove it.

### IN-02: Ownership and name regexes use `$` instead of `\Z` or `fullmatch`

**File:** `files/xvpn_ad_sync/names.py:19, 29`
**Issue:** `_MARKER_RE.match` and `USERNAME_RE.match` anchor with `$`, which also matches before a trailing `\n`.
- A Panel description `ad:guid=...\n` is accepted as a valid ownership marker, so the strict "anchored parse" is not strict.
- `panel_username("abc\n")` returns `"abc\n"`. The later `fullmatch` in `post_payload_problems` rejects it, so it ends up as `payload_invalid`, but `by_expected` and the collision logic see a name that cannot be created.

**Fix:** Use `fullmatch` in `parse_marker` and `panel_username`, or end the patterns with `\Z`.

---

_Reviewed: 2026-12-15_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
