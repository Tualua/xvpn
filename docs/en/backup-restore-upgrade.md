[Русская версия](../ru/backup-restore-upgrade.md)

# Backup, restore, update and rollback

All commands run from the controller. The Panel database is the only state that cannot be recreated: it holds users,
squads, the node objects and the Reality keys. The Panel stack is `remnawave-db` (PostgreSQL), `remnawave-redis`
(Valkey, a cache only), the backend and the subscription page, running as the user `rw-panel`.

## Backups

> **Warning:** a backup archive holds the full Panel database and every Panel secret, unencrypted. On the host it is
> mode 0600 inside a 0700 directory, but every copy that leaves the host (including the controller archive you pass as
> `xvpn_backup_restore_src`) must be stored encrypted (for example with age or gpg) and with restricted access, and
> decrypted only right before the restore.

The role `backup` installs `/usr/local/sbin/xvpn-panel-backup` and a daily systemd user timer of `rw-panel`.

| Item | Value |
|------|-------|
| Directory | `xvpn_backup_dir`, default `/var/lib/xvpn/rw-panel/backups`, mode 0700, owner `rw-panel` |
| Name | `xvpn-panel-<UTC timestamp>.tar` (scheduled), `xvpn-panel-<UTC timestamp>-pre-update.tar` (before an update) |
| Content | `db.dump` (`pg_dump` custom format), a copy of `panel-secrets.yml`, `manifest.yml` |
| Schedule | `xvpn_backup_calendar` (systemd `OnCalendar`, default `daily`) |
| Rotation | newest `xvpn_backup_keep` scheduled archives (default 7) and `xvpn_backup_keep_pre_update` pre-update archives (default 3), counted separately |
| Age check | hourly system service `xvpn-panel-backup-age`; it fails, and raises the failure hook, when the newest scheduled archive is older than `xvpn_backup_max_age_hours` (default 50) |

> **Warning: a backup archive is critically sensitive.** It contains the whole database and the Panel secrets (admin,
> JWT and database secrets, the stored API material). Whoever holds an archive controls your installation. Keep the
> directory private, copy archives off the host yourself (the collection does not ship them anywhere; off-site copies are
> not part of v1) and protect the copies like a password vault: encrypt them and restrict access.

Notes on the age check:

- On an installation upgraded from an earlier version no archive exists yet. The first baseline is then the `.deployed`
  marker in the backup directory (written by the first run that includes the role), not an archive.
- `xvpn_backup_max_age_hours` must stay above two `xvpn_backup_calendar` intervals. If you move the calendar to hourly,
  lower the maximum age accordingly; if you move it to weekly, raise it.

Run a backup by hand on the Panel host (the last stdout line is the archive name):

```bash
sudo -u rw-panel env XDG_RUNTIME_DIR=/run/user/$(id -u rw-panel) /usr/local/sbin/xvpn-panel-backup --kind scheduled
```

## Restore

`playbooks/restore.yml` replaces the Panel database with the content of an archive. It is destructive: every change made
after the archive was taken is lost, so it refuses to run without `xvpn_backup_restore_confirm=true`.

> **Warning:** the archive is not encrypted. Keep the controller copy used for `xvpn_backup_restore_src` encrypted at
> rest and decrypt it only right before the restore (see the warning under Backups).

Same host, newest scheduled archive:

```bash
ansible-playbook -i inventory/hosts.yml xvpn.remnawave.restore -e xvpn_backup_restore_confirm=true
```

Same host, a named archive from the backup directory:

```bash
ansible-playbook -i inventory/hosts.yml xvpn.remnawave.restore \
  -e xvpn_backup_restore_confirm=true -e xvpn_backup_restore_archive=xvpn-panel-20260101T031500Z.tar
```

New host (the Panel group of the inventory points to the new machine, DNS of the Panel and subscription domains must
already point to it): give the path of the archive on the controller. It is copied to the Panel host and removed after the
restore. `xvpn_backup_restore_src` and `xvpn_backup_restore_archive` are mutually exclusive.

```bash
ansible-playbook -i inventory/hosts.yml xvpn.remnawave.restore \
  -e xvpn_backup_restore_confirm=true -e xvpn_backup_restore_src=/secure/place/xvpn-panel-20260101T031500Z.tar
```

The run validates the archive, stages the archived secrets, brings the stack to the declared state (on a new host this
creates an empty database first), replaces the database content, reconciles the API token and the subscription page and
prints a reminder. If the archive is refused or pg_restore fails, the database stays unchanged (single transaction): the
run removes the staged copy and the incoming archive, starts again the backend and the subscription page that were
running and then fails. Afterwards:

- A node registered after the archive was taken is unknown to the restored Panel: run the node playbook with
  `-e xvpn_node_rekey=true` for it (see [Node host](node.md)).
- On a new host move DNS to it if the Panel domain moved.

## Update by changing a tag

Versions are never floating. To update, change the pinned image variable in the inventory and run the playbook again:

| Component | Variable |
|-----------|----------|
| Panel backend | `xvpn_panel_backend_image` |
| PostgreSQL | `xvpn_panel_postgres_image` |
| Valkey | `xvpn_panel_valkey_image` |
| Subscription page | `xvpn_panel_subscription_image` |
| Traefik | `xvpn_edge_traefik_image` |
| Decoy site | `xvpn_edge_decoy_image` |
| Node | `xvpn_node_image` |

**Image reference rule.** Every reference needs an explicit registry host and an exact tag. Docker Hub shorthand such as
`postgres:18.4` is refused; write the registry host: `docker.io/library/postgres:18.4`. Floating tags (`latest`, `dev`,
`main`, `master`, `edge`, `nightly`, `rolling`, `stable`) are refused too. Keep the backend and the node on the same minor
line (3.4.x), they are released in lockstep.

What an update run does before it changes a unit of the Panel stack:

1. It compares the refs of the deployed units with the refs about to be deployed.
2. When the backend, PostgreSQL, Valkey or the subscription page changes, it takes an automatic pre-update dump
   (`xvpn-panel-<timestamp>-pre-update.tar`). A failed dump fails the run before any unit changes.
3. It records previous and current refs and the dump name in the state file (below).

Nothing is dumped on a first installation or during a rollback. Check mode (`--check`) skips the dump and prints what a
real run would do.

If the Panel stack is stopped when you change a tag, the run fails with
`remnawave-db.service is not running in the rw-panel user manager, so the pre-update dump cannot run`. Recovery: start the
stack with the currently deployed refs (run `xvpn.remnawave.panel` with the tag change reverted, or start the units),
then apply the tag change again; or revert the refs in the inventory.

### State file

The update path records its decisions in a root-owned file on every host, `/var/lib/xvpn/state/image-tags.yml` (the path
is `xvpn_podman_rootless_home_root` plus `/state`). Per component it holds `previous`, `current` and, for the Panel stack,
`predump`, the name of the pre-update archive. Read it before a rollback:

```bash
sudo cat /var/lib/xvpn/state/image-tags.yml
```

This is also the supported preview of a rollback: the components whose `previous` differs from `current` are what the
rollback returns.

### PostgreSQL major upgrade (manual)

A PostgreSQL major change is not done in place (the data directory belongs to its major). If `xvpn_panel_postgres_image`
changes the major, the run stops before any change and tells you so. Procedure:

1. Take a dump and copy it off the host: `xvpn-panel-backup --kind scheduled` on the Panel host, then copy the archive to
   the controller.
2. Stop the Panel stack and move the old data volume away (or remove it once the archive is safe).
3. Set the new image in `xvpn_panel_postgres_image` and run `xvpn.remnawave.panel`: it creates an empty cluster of the new
   major.
4. Restore the archive with `xvpn.remnawave.restore` (same host, `xvpn_backup_restore_archive`, or
   `xvpn_backup_restore_src`) and `xvpn_backup_restore_confirm=true`.

## Rollback

`playbooks/rollback.yml` returns the hosts to the image refs recorded before the last update. On the Panel host it also
restores the pre-update archive, so **every change made in the Panel after the update is lost**. It refuses to run
without `xvpn_rollback_confirm=true`, and refuses when no targeted host has anything to roll back.

```bash
ansible-playbook -i inventory/hosts.yml xvpn.remnawave.rollback -e xvpn_rollback_confirm=true
```

Per host the rollback set is every component whose previous ref differs from the current one and is not rolled back yet;
a component the update did not touch is never part of it. Panel and edge units are rendered by the same roles as a normal
run (`panel.yml` and `node.yml`), with the previous refs.

**Afterwards put the previous refs into the inventory.** The run prints them per host. Until the inventory changes, the
next normal run updates the host again, and so does every later run: hosts outside the rollback set also re-apply the
inventory refs until you change them. Use `--limit` to roll back a subset of hosts only after reading the state file.
