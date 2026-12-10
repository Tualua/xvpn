# API Coverage — Remnawave Panel API (backend 3.4.11), phase 7 surface

> Full coverage by default. Opt-outs are explicit, reasoned decisions.
> Scope: the capabilities of the Panel API that touch LAN access by internal-squad membership on a node.
> Capabilities integrated in v1.0 (config profiles, nodes, hosts, internal-squad inbound membership, keygen, system)
> stay integrated through the existing modules and are listed for completeness.

| capability | decision | reason |
|---|---|---|
| users.stream (GET /api/users/stream, keyset) | INTEGRATE | |
| users.list (GET /api/users?start&size, offset) | OPT-OUT | not needed: users.stream covers the same read and is immune to concurrent creates/deletes (07-02 decision) |
| users.get-by-id / by-uuid / by-username | OPT-OUT | not needed: membership is computed from one full read, per-user reads would be N requests |
| users.create / update / delete | OPT-OUT | explicitly out of scope: the role never changes users or memberships (LSQ-01, D-09); user lifecycle is the Phase 8 sync |
| users.enable / disable / reset-traffic / revoke-subscription | OPT-OUT | explicitly out of scope: status does not enter the lists (D-08); lifecycle actions are Phase 8. Note: enable/disable and the membership PATCH (users.update) are called only by the e2e test stand fixture (07-13 side_effect, through the spike helper) to prove D-08; the role and modules never call them |
| users.bulk actions | OPT-OUT | explicitly out of scope: Phase 8 sync |
| internal-squads.list (GET /api/internal-squads) | INTEGRATE | |
| internal-squads.members-count (info.membersCount on the list) | INTEGRATE | cross-check warning only (assumed field path, 07-02) |
| internal-squads.create / update / delete | OPT-OUT | explicitly out of scope: LAN squads are created by the operator in the Panel, the role never creates them (locked decision); inbound membership of node squads stays the v1.0 module |
| internal-squads.add-users / remove-users (bulk membership) | OPT-OUT | explicitly out of scope: membership is manual in this phase, AD sync owns it in Phase 8 |
| internal-squads.accessible-nodes | OPT-OUT | not needed: node access is derived from xvpn_node_squads membership in the same users read |
| config-profiles.update (PATCH /api/config-profiles) | INTEGRATE | existing module remnawave_config_profile, extended with lan_squads / lan_squad_users |
| config-profiles.list / get | INTEGRATE | existing read path of remnawave_config_profile |
| config-profiles.create / delete | INTEGRATE | existing v1.0 behavior, unchanged |
| nodes.* (register, restart, status) | INTEGRATE | existing remnawave_node, unchanged |
| hosts.* | INTEGRATE | existing remnawave_host, unchanged |
| keygen / x25519 | INTEGRATE | existing remnawave_config_profile key generation, unchanged |
| system.metadata (version check) | INTEGRATE | existing RemnawaveClient version check, unchanged |
| api-tokens.* | OPT-OUT | not needed in this phase: the Panel role provisions the token (v1.0); the scoped sync token is Phase 8 (ADOP-02) |
| subscriptions / subscription-settings / external-squads / hwid / infra-billing / snippets | OPT-OUT | not needed: unrelated to LAN routing by squad |
