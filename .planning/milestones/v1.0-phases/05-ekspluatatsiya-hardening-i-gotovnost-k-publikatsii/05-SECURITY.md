---
phase: "05"
slug: "ekspluatatsiya-hardening-i-gotovnost-k-publikatsii"
status: verified
threats_open: 0
asvs_level: 1
created: "2026-12-05"
---

# Phase 05 — Security

> Per-phase security contract: threat register, accepted risks, and audit trail.

Verified at HEAD 1eca068 (after quick fixes 261203-a71, 261204-38q, 261204-vw9, 261205-7yk) by gsd-security-auditor, ASVS L1, block_on high.

---

## Trust Boundaries

| Boundary | Description |
|----------|-------------|
| PyPI -> CI runner | tooling installed by pip on every leg |
| CI result -> release decision | a green matrix is the evidence for QA-06 |
| inventory/vault -> host | webhook URL (secret) crosses into host files |
| host -> external webhook | outbound POST with host/unit names |
| systemd unit name -> hook script | the instance name `%i` is an input to a root script |
| rw-panel user manager -> Postgres container | dump of all Panel data (Reality keys, secrets) |
| backup directory -> operator | archive with secrets leaves the host by operator action |
| rw-panel user manager -> operator | silent stop of the user timer must still be noticed |
| ACME renewal -> operator | a renewal failure must become visible before clients see an expired certificate |
| inventory targets -> root script | target strings become openssl arguments |
| ACME renewal on the node -> operator | a failed renewal on a node must become visible |
| archive content -> Postgres | dump replaces the whole Panel database |
| operator flag -> destructive run | restore without explicit intent must not run |
| controller archive -> Panel host | operator-supplied tar crosses into a root/rw-panel context |
| inventory image refs -> registry pull | operator-chosen refs decide what code runs |
| inventory image refs -> Panel database | a newer backend migrates the schema on start |
| state file -> rollback | host-local file decides which refs/data are restored later |
| Internet -> sshd | brute force / credential stuffing on the SSH port |
| controller -> host (SSH) | the Ansible session itself must survive the change |
| EPEL -> host | packages installed as root |
| BaseOS updates -> host | packages installed as root without an operator present |
| repository example -> operator inventory | users copy example values into production |
| repository docs/examples -> operator actions | operators configure hosts from the reference and the example |
| documentation -> operator actions | operators follow the docs for destructive and security-relevant steps |
| Russian documentation -> operator actions | Russian-speaking operators follow these guides for destructive and security-relevant steps |

---

## Threat Register

| Threat ID | Plan | Category | Component | Severity | Disposition | Mitigation | Status |
|-----------|------|----------|-----------|----------|-------------|------------|--------|
| T-05-01 | 01 | Repudiation | a leg labelled 2.22 actually runs 2.21 (pip resolution on Python 3.12) and reports false coverage | medium | mitigate | `ansible-core==<line>.*` pin on the pip command and the `Assert the ansible-core line` step on every leg | closed |
| T-05-02 | 01 | Tampering | lint findings hidden by skip_list/profile change instead of fixed | low | mitigate | acceptance: `.ansible-lint` unchanged; decoy.yml whitespace-only fix | closed |
| T-05-SC | 01-18 (18 plans) | Tampering | third-party installs (phase-wide reserved ID shared by every Phase 5 plan): PyPI tooling, Galaxy collections, RPMs, images | high | mitigate | No new package: ansible-core 2.22.x is the same PyPI project already pinned (range widened only); molecule/ansible-lint/yamllint pins unchanged; any tool bump stays on the same project within 26.11.x | closed |
| T-05-04 | 02 | Information Disclosure | webhook URL in ps, Ansible output or repo | high | mitigate | URL only in `-K` curl config 0600 (root / service user); `no_log` + `diff: false`; check_no_log SENSITIVE + SECRET_FILE, each proven by a self_test() decoy; gitleaks `webhook_url` with self-test | closed |
| T-05-06 | 02 | Spoofing | webhook to unexpected scheme/host (file://, redirects to http) | medium | mitigate | assert https (http only with explicit flag), `--proto '=http,https' --proto-redir '=https'`, placeholders refused | closed |
| T-05-07 | 02 | Information Disclosure | failure message leaks journal content to a third-party webhook | medium | mitigate | message built from hostname, unit name and systemd Result only (safe alphabet) | closed |
| T-05-33 | 02 | Tampering | crafted unit instance name injects shell/curl arguments into the root hook | medium | mitigate | `%i` reduced to `[A-Za-z0-9@._-]`, quoted expansion, body built by literal substitution, URL only from the root-owned config | closed |
| T-05-03 | 03 | Information Disclosure | backup archive (DB dump + panel-secrets.yml) readable by others | high | mitigate | `umask 077`, archive 0600, dir 0700 owner rw-panel, tmp dir inside the 0700 dir; documented as critically sensitive (Plan 05-17) | closed |
| T-05-05 | 03 | Tampering | failed/partial dump rotates out good archives (silent backup loss) | high | mitigate | tmp + mv under pipefail, `pg_restore --list` before mv, rotation only after mv, same-kind count, refuse overwrite; VM negative `backup-db-stopped` | closed |
| T-05-47 | 03 | Information Disclosure | Postgres password read by the backup script | medium | mitigate | read from the rw-panel 0600 postgres.env inside the root-owned script; passed to podman exec by name only (`--env PGPASSWORD`), never in argv/ps; no `set -x`; grep gate on `PGPASSWORD=` after `--env`/`-e` == 0 | closed |
| T-05-09 | 03 | Elevation of Privilege | script executed by the user manager from a user-writable path | medium | mitigate | script root:root 0755 in /usr/local/sbin; settings baked into the root-owned script; nothing executable in the rw-panel home | closed |
| T-05-08 | 04 | Repudiation | backup silently stops (timer disabled, linger off) | medium | mitigate | system timer `xvpn-panel-backup-age` with OnFailure; VM proof with aged archives | closed |
| T-05-34 | 04 | Information Disclosure | webhook URL visible at runtime in process arguments or the journal | high | mitigate | curl `-K` config only; VM grep of `journalctl -b` and `ps -eo args` for the sink path | closed |
| T-05-35 | 05 | Denial of Service | renewal fails silently and the Panel certificate expires | high | mitigate | daily check with a 14-day threshold (below the 30-day renewal window), OnFailure hook, VM failure case | closed |
| T-05-36 | 05 | Spoofing | the check passes on the Traefik default or a wrong certificate | medium | mitigate | `-checkhost <domain>` and issuer refusal of `TRAEFIK DEFAULT CERT`; SNI probe against the real entrypoint | closed |
| T-05-37 | 05 | Tampering | crafted target strings inject arguments into the root check script | low | mitigate | assert address/servername patterns before rendering; script reads the file with quoted expansions | closed |
| T-05-38 | 06 | Denial of Service | node self-steal certificate expires unnoticed (Reality target fails, clients lose the decoy) | high | mitigate | daily check through 127.0.0.1:8443 with the shared hook; VM failure case on all four legs | closed |
| T-05-46 | 06 | Tampering | role defaults loaded with a precedence above inventory would override the operator's image refs/paths in restore/rollback | medium | mitigate | defaults exposed only through include_role public (precedence 1); vars_files/include_vars of role defaults are not used; expose_defaults runs a single meta noop | closed |
| T-05-10 | 07 | Tampering | foreign archive members (extra files, non-regular entries) | high | mitigate | `tar -tvf` allowlist of exactly 3 regular files, `--no-same-owner --no-same-permissions`, 0700 stage dir owned by rw-panel (crafted-archive proofs in 05-08) | closed |
| T-05-11 | 07 | Denial of Service | accidental restore wipes newer data | high | mitigate | `xvpn_backup_restore_confirm` asserted first; VM negative restore-unconfirmed with unchanged InvocationID | closed |
| T-05-13 | 07 | Information Disclosure | restored secrets printed in output | high | mitigate | `no_log` + `diff: false` on every task reading/copying panel-secrets.yml; check_no_log.py gate | closed |
| T-05-48 | 07 | Information Disclosure | a task copying the staged panel-secrets.yml under `.restore/` without no_log escapes the gate (SECRET_FILE matched only .env and /secrets/) | medium | mitigate | SECRET_FILE extended to `/.restore/` and `panel-secrets.yml`; self_test() decoy `decoy restore staging` proven load-bearing | closed |
| T-05-49 | 07 | Information Disclosure | Postgres password used by pg_restore in restore_apply | medium | mitigate | password expands inside remnawave-db from its own EnvironmentFile (`PGPASSWORD="$POSTGRES_PASSWORD"` in a single-quoted `sh -c` body); never in Ansible vars, host argv or ps; grep gate on `PGPASSWORD=` after `--env`/`-e` == 0 | closed |
| T-05-14 | 07 | Tampering | dump from another Postgres major restored into this cluster | medium | mitigate | manifest `postgres_major` must equal the configured image major (D-09); crafted proof in 05-08 | closed |
| T-05-12 | 08 | Tampering | archive secrets silently replace different host secrets (DB unreadable, token chaos) | medium | mitigate | immutable-key equality check before any change; VM negative restore-secrets-mismatch | closed |
| T-05-39 | 08 | Tampering | crafted archive with traversal or link members writes outside the stage dir | high | mitigate | names with `/` and non-regular entries refused before extraction; `--no-same-owner --no-same-permissions`; VM negatives traversal/extra/format/major | closed |
| T-05-15 | 09 | Tampering | floating/untagged refs pull unreviewed code | high | mitigate | shared validator on all 7 images; floating defaults pinned to exact tags with recorded digests; negatives per role (panel, edge in the container scenario, node in the node scenario) with unit sha256 unchanged | closed |
| T-05-16 | 10 | Denial of Service | Postgres major change corrupts/refuses the data dir | high | mitigate | major compare before any change (D-09); restore also checks the manifest major | closed |
| T-05-19 | 10 | Tampering | state file edited by a service user to point rollback at an attacker archive | medium | mitigate | state dir root 0700, file root 0600; the archive still passes restore_validate (05-11) | closed |
| T-05-40 | 10 | Denial of Service | pre-update dump cannot run on an upgraded Phases 2-4 host and the update proceeds without a dump | high | mitigate | pre_update includes script.yml (creates dir + script) and fails when the dump fails; VM case starts without the backup dir and the script | closed |
| T-05-17 | 11 | Tampering | rollback restores a wrong/foreign archive or dumps the migrated DB again | high | mitigate | predump name from the root-owned 0600 state file; restore_validate allowlist; rollback flag skips the dump; VM count check | closed |
| T-05-18 | 11 | Repudiation | operator does not know rollback lost data / will be re-updated | medium | mitigate | data-loss warning before apply, reminder after, confirm flag; negatives rollback-unconfirmed/rollback-twice | closed |
| T-05-20 | 12 | Denial of Service | operator locked out after PasswordAuthentication no | high | mitigate | key-session guard from the sshd journal before the change, `sshd -t` validate, reload not restart, `sshd -T` assert; VM legs reconnect | closed |
| T-05-21 | 12 | Spoofing | password brute force on SSH | high | mitigate | keys only, MaxAuthTries 3, LoginGraceTime 30 (fail2ban in Plan 05-13) | closed |
| T-05-25 | 12 | Elevation of Privilege | weak SSH crypto via hand-made cipher lists | low | mitigate | no cipher/MAC/KEX keys (crypto-policies), grep gate | closed |
| T-05-22 | 13 | Denial of Service | fail2ban bans the operator/CI | medium | mitigate | ignoreip loopback + `xvpn_hardening_fail2ban_ignoreip`; both VM stands set the vagrant-libvirt management network (192.168.121.0/24) and the verifier proves the controller address lies in it; operator guidance documented (05-17) | closed |
| T-05-23 | 13 | Tampering | EPEL as an extra root package source | medium | accept | Required by HARD-02 (fail2ban only in EPEL); official epel-release / oracle-epel-release-el10 packages with their GPG keys; `xvpn_hardening_epel_manage` for mirrored repos | closed |
| T-05-41 | 13 | Spoofing | repeated SSH login attempts from one address | medium | mitigate | sshd jail maxretry 5/findtime 10m/bantime 1h with firewalld rich rules; VM ban/unban proof | closed |
| T-05-24 | 14 | Denial of Service | automatic updates break running containers or need a reboot nobody notices | medium | mitigate | security-only, reboot never by default, OnFailure hook on dnf-automatic, daily needs-restarting check with the hook | closed |
| T-05-42 | 14 | Repudiation | a hardening component is assumed active while its toggle is off | low | mitigate | toggles documented as "not managed"; container proof that off creates nothing; docs list manual removal (05-17) | closed |
| T-05-26 | 15 | Information Disclosure | real-looking secrets in examples copied to production | high | mitigate | vault references + `<from vault>` placeholders only; gitleaks over examples/ (placeholder rule gate in 05-16) | closed |
| T-05-27 | 15 | Tampering | unedited example deployed (wrong domains, staging CA forgotten) | medium | mitigate | example.com domains and `<from vault>` refused by role asserts; header comments; staging-to-production note | closed |
| T-05-28 | 15 | Repudiation | CI proves a configuration different from the published example | medium | mitigate | node-vm converge loads the example files first and runs the full site.yml | closed |
| T-05-31 | 16 | Tampering | docs drift from role interfaces (wrong variable names) | medium | mitigate | generated docs/variables.md with --check; undocumented defaults fail the generator | closed |
| T-05-43 | 16 | Information Disclosure | a real secret committed into vault.yml.example | high | mitigate | check_examples placeholder rule + gitleaks over examples/ | closed |
| T-05-29 | 17 | Information Disclosure | operators treat backup archives as harmless and leave them exposed | high | mitigate | archive sensitivity stated in the EN backup guide (acceptance grep `sensitive`) | closed |
| T-05-30 | 17 | Denial of Service | operators run restore/rollback without understanding data loss | medium | mitigate | guide explains the confirm flags and the data-loss window | closed |
| T-05-32 | 17 | Elevation of Privilege | troubleshooting advice to disable SELinux | medium | mitigate | troubleshooting guide states never permissive, use ausearch and report the AVC | closed |
| T-05-44 | 18 | Information Disclosure | the RU backup guide omits the archive sensitivity and operators leave archives exposed | high | mitigate | acceptance grep `чувствител` in the RU backup guide | closed |
| T-05-45 | 18 | Elevation of Privilege | the RU troubleshooting guide lacks the never-permissive rule | medium | mitigate | acceptance greps `ausearch` and `permissive` in the RU troubleshooting guide | closed |

*Status: open · closed · open — below high threshold (non-blocking)*
*Evidence (file:line / test case) for every row is in the audit trail run of 2026-12-05 (gsd-security-auditor verdict SECURED).*

---

## Accepted Risks Log

| Risk ID | Threat Ref | Rationale | Accepted By | Date |
|---------|------------|-----------|-------------|------|
| AR-05-01 | T-05-23 | fail2ban comes from EPEL (not BaseOS); documented in docs/en/hardening-alerts.md, `xvpn_hardening_epel_manage` switch | plan 05-13 (D-17) | 2026-12-02 |
| AR-05-02 | 05-REVIEW WR-02 | Lockout guard does not relate `PermitRootLogin no` to a root login user; documented in docs/en/hardening-alerts.md and docs/{en,ru}/troubleshooting.md instead of a code guard | user | 2026-12-04 |
| AR-05-03 | 05-REVIEW WR-05 | Rollback state may be overwritten on retry after a partial multi-image update; deferred to ROADMAP backlog 999.1 | user | 2026-12-03 |
| AR-05-04 | 05-REVIEW IN-03 | Backup archives are unencrypted; prominent warning in docs/{en,ru}/backup-restore-upgrade.md, no encryption feature in v1 | user | 2026-12-04 |
| AR-05-05 | 05-REVIEW IN-04 | `xvpn_common_firewalld_offline` gates systemd ops in hardening; refactor only, not user-visible; deferred | user | 2026-12-04 |

*Accepted risks do not resurface in future audit runs.*

---

## Notes

- Info (non-blocking): project gitleaks rules (`.gitleaks.toml`) match `\bxvpn_...` and therefore miss `vault_xvpn_*` keys; T-05-43 is still closed by `scripts/check_examples.py` placeholder rules and default gitleaks rules. **Resolved 8f749db (2026-12-05):** both project rules now match `(?:vault_)?xvpn_`, self-test case `planted-vault-secret` in scripts/check.sh.

---

## Security Audit Trail

| Audit Date | Threats Total | Closed | Open | Run By |
|------------|---------------|--------|------|--------|
| 2026-12-05 | 67 rows (50 unique IDs) | 67 | 0 | gsd-security-auditor (opus) |

---

## Sign-Off

- [x] All threats have a disposition (mitigate / accept / transfer)
- [x] Accepted risks documented in Accepted Risks Log
- [x] `threats_open: 0` confirmed
- [x] `status: verified` set in frontmatter

**Approval:** verified 2026-12-05
