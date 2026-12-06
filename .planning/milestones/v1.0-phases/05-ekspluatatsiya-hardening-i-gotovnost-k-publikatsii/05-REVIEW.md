---
phase: 05-ekspluatatsiya-hardening-i-gotovnost-k-publikatsii
reviewed: 2026-12-03T00:00:00Z
depth: standard
files_reviewed: 107
files_reviewed_list:
  - .github/workflows/lint.yml
  - .github/workflows/molecule-container.yml
  - .github/workflows/molecule-node-vm.yml
  - .github/workflows/molecule-vm.yml
  - .gitleaks.toml
  - examples/inventory/group_vars/all.yml
  - examples/inventory/group_vars/remnawave_nodes.yml
  - examples/inventory/group_vars/remnawave_panel.yml
  - examples/inventory/host_vars/node1.yml
  - examples/inventory/hosts.yml
  - examples/inventory/vault.yml.example
  - examples/requirements.yml
  - examples/site.yml
  - extensions/molecule/container/converge.yml
  - extensions/molecule/container/verify.yml
  - extensions/molecule/node-vm/converge.yml
  - extensions/molecule/node-vm/ops/alerts.yml
  - extensions/molecule/node-vm/ops/rollback.yml
  - extensions/molecule/node-vm/prepare.yml
  - extensions/molecule/node-vm/side_effect.yml
  - extensions/molecule/node-vm/vars/node-vm.yml
  - extensions/molecule/node-vm/verify.yml
  - extensions/molecule/node/converge.yml
  - extensions/molecule/node/verify.yml
  - extensions/molecule/shared/files/xvpn_webhook_sink.py
  - extensions/molecule/shared/nested_playbook_run.yml
  - extensions/molecule/shared/ops_snapshot_panel.yml
  - extensions/molecule/shared/panel_marker.yml
  - extensions/molecule/shared/restore_refusal.yml
  - extensions/molecule/shared/templates/xvpn-fixture.container.j2
  - extensions/molecule/shared/verify_hardening.yml
  - extensions/molecule/shared/webhook_sink.yml
  - extensions/molecule/vm/ops/alerts.yml
  - extensions/molecule/vm/ops/backup.yml
  - extensions/molecule/vm/ops/restore.yml
  - extensions/molecule/vm/ops/restore_new_host.yml
  - extensions/molecule/vm/ops/update_rollback.yml
  - extensions/molecule/vm/prepare.yml
  - extensions/molecule/vm/side_effect.yml
  - extensions/molecule/vm/vars/panel.yml
  - extensions/molecule/vm/verify.yml
  - playbooks/node.yml
  - playbooks/panel.yml
  - playbooks/restore.yml
  - playbooks/rollback.yml
  - requirements-dev.txt
  - roles/backup/defaults/main.yml
  - roles/backup/meta/argument_specs.yml
  - roles/backup/meta/main.yml
  - roles/backup/tasks/main.yml
  - roles/backup/tasks/pre_update.yml
  - roles/backup/tasks/restore_apply.yml
  - roles/backup/tasks/restore_stage.yml
  - roles/backup/tasks/restore_subpage.yml
  - roles/backup/tasks/restore_validate.yml
  - roles/backup/tasks/script.yml
  - roles/backup/templates/xvpn-panel-backup-age.service.j2
  - roles/backup/templates/xvpn-panel-backup-age.timer.j2
  - roles/backup/templates/xvpn-panel-backup.service.j2
  - roles/backup/templates/xvpn-panel-backup.sh.j2
  - roles/backup/templates/xvpn-panel-backup.timer.j2
  - roles/edge/defaults/main.yml
  - roles/edge/meta/argument_specs.yml
  - roles/edge/tasks/decoy.yml
  - roles/edge/tasks/main.yml
  - roles/hardening/defaults/main.yml
  - roles/hardening/handlers/main.yml
  - roles/hardening/meta/argument_specs.yml
  - roles/hardening/meta/main.yml
  - roles/hardening/tasks/dnf_automatic.yml
  - roles/hardening/tasks/fail2ban.yml
  - roles/hardening/tasks/main.yml
  - roles/hardening/tasks/ssh.yml
  - roles/hardening/templates/50-xvpn-notify.conf.j2
  - roles/hardening/templates/50-xvpn-sshd.local.j2
  - roles/hardening/templates/xvpn-reboot-check.service.j2
  - roles/hardening/templates/xvpn-reboot-check.timer.j2
  - roles/node/tasks/present.yml
  - roles/notify/defaults/main.yml
  - roles/notify/meta/argument_specs.yml
  - roles/notify/meta/main.yml
  - roles/notify/tasks/cert_check.yml
  - roles/notify/tasks/main.yml
  - roles/notify/tasks/user_hook.yml
  - roles/notify/templates/xvpn-cert-check.service.j2
  - roles/notify/templates/xvpn-cert-check.sh.j2
  - roles/notify/templates/xvpn-cert-check.timer.j2
  - roles/notify/templates/xvpn-notify.sh.j2
  - roles/notify/templates/xvpn-notify@.service.j2
  - roles/panel/defaults/main.yml
  - roles/panel/meta/argument_specs.yml
  - roles/panel/tasks/expose_defaults.yml
  - roles/panel/tasks/main.yml
  - roles/panel/tasks/secrets.yml
  - roles/podman_rootless/defaults/main.yml
  - roles/podman_rootless/meta/argument_specs.yml
  - roles/podman_rootless/tasks/expose_defaults.yml
  - roles/podman_rootless/tasks/image_deployed.yml
  - roles/podman_rootless/tasks/image_ref_validate.yml
  - roles/podman_rootless/tasks/image_state.yml
  - scripts/check.sh
  - scripts/check_docs_links.py
  - scripts/check_examples.py
  - scripts/check_no_log.py
  - scripts/gen_variables.py
  - tests/unit/test_check_examples.py
  - tests/unit/test_gen_variables.py
findings:
  critical: 0
  warning: 7
  info: 5
  total: 12
status: issues_found
---

# Phase 5: Code Review Report

**Reviewed:** 2026-12-03
**Depth:** standard
**Files Reviewed:** 107
**Status:** issues_found

## Summary

Shipped role code (backup, notify, hardening, podman_rootless image state, panel secrets, edge, node), the restore/rollback playbooks, the shell scripts run by systemd, the Python check scripts and the CI workflows were read in full. Molecule scenario files, `meta/argument_specs.yml`, `gen_variables.py` and the unit tests were skimmed only (lower priority). The necessity reference was not consulted, so no `necessity:` count is given.

The secret-handling discipline is solid: the Postgres password never reaches argv, the webhook URL lives only in a 0600 curl config read with `-K`, the restore validates the tar member names and types before extraction, and the archive name is regex-restricted (no path traversal). No critical issues were found. The warnings are mostly edge-case correctness and lockout/robustness gaps.

## Warnings

### WR-01: Digest-pinned Postgres refs break the major-version logic (manifest, restore gate, pre-update gate)

**File:** `roles/backup/templates/xvpn-panel-backup.sh.j2:27`, `roles/backup/tasks/restore_validate.yml:258`, `roles/backup/tasks/pre_update.yml:56-59`
**Issue:** `image_ref_validate.yml` accepts `docker.io/library/postgres:18.4@sha256:<64 hex>` (tag plus digest). The major is then derived with `.split(':')[-1]`, which for such a ref is the hex digest, not the tag.
- The backup manifest records `postgres_major` as the leading digits of the hash, or `0` when the hash starts with a letter.
- `restore_validate` compares that value with `regex_search('^[0-9]+')` of the same digest, which is `None` when the hash starts with a letter, so the comparison fails and a valid restore is refused.
- `pre_update.yml` compares the digests as majors. Any digest bump on the same tag therefore fails with the "Postgres major changes" assert, which blocks digest-pinned updates entirely.

**Fix:** Strip the digest and take the tag before parsing, in all three places. For example `ref | split('@') | first | split('/') | last | split(':') | last`, in the shell template as `${ref%%@*}` followed by `${...##*:}`.

### WR-02: SSH hardening can lock out the automation account (`PermitRootLogin no` with a root session)

**File:** `roles/hardening/tasks/ssh.yml:28-31, 76-86`
**Issue:** The lockout guard proves that the current session used a public key, but it never relates `xvpn_hardening_ssh_permit_root_login: no` to the login user. When `ansible_user` is `root`, the drop-in is applied and later runs (and any new SSH connection) are refused. If root is the only account, the host is lost. `xvpn_hardening_ssh_login.stdout` is already available.
**Fix:**
```yaml
- name: Hardening SSH | refuse to forbid root login for a root session
  ansible.builtin.assert:
    that:
      - not (xvpn_hardening_ssh_permit_root_login == 'no' and (xvpn_hardening_ssh_login.stdout | trim) == 'root')
    fail_msg: "the session logs in as root; PermitRootLogin no would lock out this automation account"
    quiet: true
```

### WR-03: Certificate check has no timeout and can hang forever

**File:** `roles/notify/templates/xvpn-cert-check.sh.j2:17-19`, `roles/notify/templates/xvpn-cert-check.service.j2:7-9`
**Issue:** `openssl s_client -connect` has no timeout. If Traefik accepts the TCP connection but stalls the handshake (for example during startup or with a wrong entrypoint), the probe never returns. The oneshot service has no `TimeoutStartSec` (oneshot defaults to infinity), so the daily timer cannot fire again and no alert is raised. The check meant to detect trouble stays silent.
**Fix:** Wrap the probe as `timeout 20 openssl s_client ...` and add `TimeoutStartSec=300` to the service.

### WR-04: Backup directory mode flips between runs (non-idempotent)

**File:** `roles/backup/tasks/script.yml:17-23` vs `roles/backup/tasks/restore_validate.yml:128-135`
**Issue:** `script.yml` sets `{{ xvpn_backup_dir }}` to `0700`. `restore_validate.yml` (controller-archive path) sets the same directory to `0750`. After one restore from a controller archive, the next `panel.yml` run reports `changed` and resets the mode. This breaks the idempotence goal. It also contradicts the "keep it private" comment in `defaults/main.yml`.
**Fix:** Use `0700` in `restore_validate.yml`, or drop that task, since `script.yml` already guarantees the directory.

### WR-05: Image state `previous` is overwritten on a retry after a partial update, so rollback can target the wrong refs

**File:** `roles/podman_rootless/tasks/image_state.yml:61-64`, `roles/backup/tasks/pre_update.yml:24-39`
**Issue:** The state entry is rebuilt on every run in which some component still differs: `previous: deployed`, where `deployed` is read from the unit files at that moment. If an update fails after some units were already re-rendered (for example the backend already has the new ref and Valkey does not), the retry records `previous = {backend: new, valkey: old}` and a new `predump`. The retry's dump is also taken after the new backend may already have migrated the DB. A later `rollback.yml` then "returns" to the new backend ref, and the pre-update archive no longer reflects the original state.
**Fix:** Keep the existing entry when `comp.current == desired` is false but `comp.current` already equals the pre-failure desired value. Or merge per key, so `previous[k]` is only written when it is absent or when `deployed[k] == comp.current[k]`. Document that the first dump of an update is the rollback source.

### WR-06: A failed restore leaves plaintext secrets staged and the subscription page stopped

**File:** `roles/backup/tasks/restore_apply.yml:97-110, 166-172`
**Issue:** On the `rescue` path the task fails before the final cleanup. The staging directory `.restore/` (a 0700 copy of `panel-secrets.yml` and `db.dump`) and `restore-incoming.tar` (a controller archive containing secrets) stay on disk. The backend is restarted, but the subscription page, which depends on `remnawave.service`, is not, although the "Panel is back" comment promises an unchanged state. The rescue also starts the backend when `xvpn_backup_restore_start: false` (rollback), which does not match that flag's meaning.
**Fix:** In `rescue`, also start `remnawave-subscription-page.service` when its unit file exists. Move the removal of `{{ xvpn_backup_restore_stage }}` and `restore-incoming.tar` into the `always` block. Gate the backend start on `xvpn_backup_restore_start | default(true)` only if a stopped backend is wanted during rollback.

### WR-07: Webhook URL is written into a curl config without escaping (config injection)

**File:** `roles/notify/tasks/main.yml:9-11, 116`, `roles/notify/tasks/user_hook.yml:18, 92`
**Issue:** The validation regex `^https://[^\s<>{}]+$` allows `"` and `\`. The value is written as `url = "{{ url }}"`. A URL containing `"` terminates the curl-config string early. A backslash is interpreted as an escape inside the quoted curl config value. Whitespace is excluded, so a full second directive cannot be injected, but a URL that is valid for the regex can still be parsed differently by curl, and the delivery silently goes elsewhere or fails. The input is the operator's own, so this is robustness rather than privilege escalation.
**Fix:** Exclude `"` and `\` in both regexes (`[^\s<>{}"\\]+`), or escape them when rendering (`| replace('\\', '\\\\') | replace('"', '\\"')`).

## Info

### IN-01: Stale default comment

**File:** `roles/backup/defaults/main.yml:318`
**Issue:** `xvpn_backup_restore_src` is documented as "reserved, not implemented yet", but `restore_validate.yml` implements it and `secrets.yml` and the Molecule scenarios use it.
**Fix:** Update the comment.

### IN-02: Webhook URL placeholder checks differ between the two entry points

**File:** `roles/notify/tasks/main.yml:11` vs `roles/notify/tasks/user_hook.yml:20`
**Issue:** `main.yml` uses `[.]?example[.](com|org|net)`, `user_hook.yml` uses `example[.](com|org|net)`. Both are unanchored and match `notexample.com`. The two copies can drift.
**Fix:** Share one validation task file, and anchor to a host-label boundary (`(^|[./@])example[.]...`).

### IN-03: Backup archives hold the DB and the Panel secrets unencrypted

**File:** `roles/backup/templates/xvpn-panel-backup.sh.j2:87-101`
**Issue:** The archive is mode 0600 in a 0700 directory, which is fine on the host. The restore design, however, encourages copying archives off-host (`xvpn_backup_restore_src`). The tar then carries every Panel credential and the whole database in clear text. There is no encryption option and the docs do not warn about it.
**Fix:** Add an optional `xvpn_backup_encrypt_recipient` (age or gpg) for the archive, or document prominently that off-host copies need encryption.

### IN-04: `xvpn_common_firewalld_offline` is used as a "no running systemd" switch in hardening

**File:** `roles/hardening/tasks/dnf_automatic.yml:67-82`, `roles/hardening/handlers/main.yml:7`, `roles/hardening/tasks/fail2ban.yml:47`
**Issue:** A firewall-named variable gates systemd operations. The notify and backup roles use their own `*_activate` flags. The inconsistent switches make the container tier hard to reason about.
**Fix:** Introduce `xvpn_hardening_activate` (like `xvpn_notify_activate`) and default it from the offline flag.

### IN-05: Example inventory vault path is inconsistent with the file layout

**File:** `examples/inventory/vault.yml.example:2`, `examples/inventory/group_vars/all.yml`
**Issue:** The comment tells the user to create `group_vars/all/vault.yml`, but the example already ships `group_vars/all.yml` as a file. Ansible loads both `all.yml` and `all/` if both exist, but the combination is confusing and easy to get wrong.
**Fix:** Move the example to `group_vars/all/main.yml` plus `all/vault.yml.example`, or point the comment at `group_vars/vault.yml`.

---

_Reviewed: 2026-12-03_
_Reviewer: Claude (gsd-code-reviewer)_
_Depth: standard_
