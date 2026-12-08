#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
"""LDAP probes of the Phase 6 Samba spike (DSGN-04, D-15). Test fixture helper, never shipped in a role.

Deliberate deviation from the stdlib-only spike helpers: python-ldap (the python3-ldap RPM from AlmaLinux AppStream) is
imported lazily, inside the functions that talk to LDAP, so the unit tests and scripts/check.sh stay stdlib-only. No
PyPI package is installed anywhere.

Subcommands:
  wait-bind  --uri U --ca-file F --bind-dn DN --password-file F [--timeout S]
  seed       --uri U --ca-file F --bind-dn DN --password-file F --bulk N [--samba-tool-cmd 'podman exec NAME']
  probe      --uri U --ca-file F --bind-dn DN --password-file F --foreign-ca-file F --out FILE --bulk N

Output is JSON on stdout (wait-bind, seed) or in --out (probe): booleans, numbers and fixture names only, never a
password and never a DN beyond the fixture tree.
"""
import argparse
import json
import secrets
import shlex
import subprocess
import sys
import time
import uuid

BASE_DN = "DC=corp,DC=test"
TREE_OU = "OU=xvpn," + BASE_DN
BULK_OU = "OU=bulk," + BASE_DN
RESTRICTED_OU = "OU=restricted," + TREE_OU
GROUP_A = "CN=vpn-a," + TREE_OU
GROUP_B = "CN=vpn-b," + TREE_OU
GROUP_R = "CN=vpn-r," + TREE_OU
OID_IN_CHAIN = "1.2.840.113556.1.4.1941"
OID_BIT_AND = "1.2.840.113556.1.4.803"
PAGED_OID = "1.2.840.113556.1.4.319"
SCOPE_SUBTREE = 2  # ldap.SCOPE_SUBTREE, spelled out so the unit tests need no python-ldap
ENABLED_USERS = ("u-direct", "u-nested", "u-outside", "u-enabled")
USER_CLASSES = ["top", "person", "organizationalPerson", "user"]


def _escape(value):
    """RFC 4515 escaping of a filter assertion value."""
    out = []
    for ch in value:
        if ch in "\\*()\x00":
            out.append("\\%02x" % ord(ch))
        else:
            out.append(ch)
    return "".join(out)


def filter_in_chain(group_dn):
    return "(memberOf:%s:=%s)" % (OID_IN_CHAIN, _escape(group_dn))


def filter_disabled():
    return "(userAccountControl:%s:=2)" % OID_BIT_AND


def guid_to_str(raw):
    """objectGUID is stored as 16 bytes in the little-endian (Microsoft) layout."""
    return str(uuid.UUID(bytes_le=bytes(raw)))


def accountexpires_is_never(value):
    if isinstance(value, bytes):
        value = value.decode("ascii", "replace")
    return str(value).strip() in ("0", "9223372036854775807")


def paged_search(conn, base, flt, attrs, size, _control=None, stats=None):
    """Collect every entry of a paged search until the final empty cookie. Referrals (dn None) are dropped."""
    if _control is None:
        from ldap.controls import SimplePagedResultsControl as _control  # noqa: N813
    ctrl = _control(True, size, b"")
    entries = []
    pages = 0
    first_page = None
    while True:
        msgid = conn.search_ext(base, SCOPE_SUBTREE, flt, attrs, serverctrls=[ctrl])
        _rtype, data, _rmsgid, ctrls = conn.result3(msgid)
        page = [(dn, attributes) for dn, attributes in data if dn is not None]
        entries.extend(page)
        pages += 1
        if first_page is None:
            first_page = len(page)
        cookies = [c.cookie for c in ctrls if c.controlType == PAGED_OID]
        if not cookies or not cookies[0]:
            break
        ctrl.cookie = cookies[0]
    if stats is not None:
        stats["pages"] = pages
        stats["first_page"] = first_page
    return entries


def _read(path):
    with open(path, encoding="utf-8") as handle:
        return handle.read().strip()


def _connect(uri, ca_file):
    import ldap

    conn = ldap.initialize(uri)
    conn.set_option(ldap.OPT_REFERRALS, 0)
    conn.set_option(ldap.OPT_PROTOCOL_VERSION, 3)
    conn.set_option(ldap.OPT_NETWORK_TIMEOUT, 15)
    conn.set_option(ldap.OPT_X_TLS_CACERTFILE, ca_file)
    conn.set_option(ldap.OPT_X_TLS_REQUIRE_CERT, ldap.OPT_X_TLS_DEMAND)
    conn.set_option(ldap.OPT_X_TLS_NEWCTX, 0)
    return conn


def _bound(args):
    conn = _connect(args.uri, args.ca_file)
    conn.simple_bind_s(args.bind_dn, _read(args.password_file))
    return conn


def cmd_wait_bind(args):
    import ldap

    start = time.monotonic()
    last = "no attempt"
    while time.monotonic() - start < args.timeout:
        try:
            conn = _bound(args)
            conn.unbind_s()
            print(json.dumps({"ready": True, "ready_seconds": round(time.monotonic() - start, 1)}))
            return 0
        except ldap.LDAPError as exc:
            last = type(exc).__name__
        time.sleep(3)
    print(json.dumps({"ready": False, "last_error": last, "ready_seconds": round(time.monotonic() - start, 1)}))
    return 1


def _user_attrs(name, uac, password=None):
    attrs = {
        "objectClass": [c.encode() for c in USER_CLASSES],
        "cn": [name.encode()],
        "sAMAccountName": [name.encode()],
        "userAccountControl": [str(uac).encode()],
    }
    if password is not None:
        attrs["unicodePwd"] = [('"%s"' % password).encode("utf-16-le")]
    return attrs


def _tool(prefix, *words):
    """Run samba-tool through the container exec prefix; True when it exited 0."""
    cmd = shlex.split(prefix) + ["samba-tool"] + list(words)
    return subprocess.run(cmd, capture_output=True, check=False, timeout=120).returncode == 0


def cmd_seed(args):
    import ldap

    counts = {"seed_created": 0, "seed_existing": 0, "seed_failed": 0}
    conn = _bound(args)

    def add(dn, attrs):
        try:
            conn.add_s(dn, list(attrs.items()))
            counts["seed_created"] += 1
            return True
        except ldap.ALREADY_EXISTS:
            counts["seed_existing"] += 1
            return True
        except ldap.LDAPError:
            counts["seed_failed"] += 1
            return False

    start = time.monotonic()
    for dn, name in ((TREE_OU, "xvpn"), (BULK_OU, "bulk"), (RESTRICTED_OU, "restricted")):
        add(dn, {"objectClass": [b"top", b"organizationalUnit"], "ou": [name.encode()]})

    # Enabled users need a password at creation: Samba (like AD) keeps a user without one disabled.
    method = "ldap"
    for name in ENABLED_USERS + ("u-restricted",):
        base = RESTRICTED_OU if name == "u-restricted" else TREE_OU
        password = "Xv1!" + secrets.token_hex(12)
        if not add("CN=%s,%s" % (name, base), _user_attrs(name, 512, password)):
            counts["seed_failed"] -= 1
            if args.samba_tool_cmd and _tool(
                args.samba_tool_cmd, "user", "create", name, password,
                "--userou=" + base.replace("," + BASE_DN, ""),
            ):
                method = "samba-tool"
                counts["seed_created"] += 1
            else:
                method = "failed"
                counts["seed_failed"] += 1
    add("CN=u-disabled,%s" % TREE_OU, _user_attrs("u-disabled", 514))

    # Groups last: members must exist. vpn-b is a member of vpn-a (the nested chain).
    def group(dn, name, members):
        add(dn, {
            "objectClass": [b"top", b"group"],
            "cn": [name.encode()],
            "sAMAccountName": [name.encode()],
            "member": [m.encode() for m in members],
        })

    group(GROUP_B, "vpn-b", ["CN=u-nested,%s" % TREE_OU])
    group(GROUP_A, "vpn-a", ["CN=u-direct,%s" % TREE_OU, GROUP_B])
    group(GROUP_R, "vpn-r", ["CN=u-restricted,%s" % RESTRICTED_OU])

    acl_applied = False
    if args.samba_tool_cmd:
        # Deny read of the intermediate OU to Authenticated Users: the bug 15515 control (informational only).
        acl_applied = _tool(args.samba_tool_cmd, "dsacl", "set", "--objectdn=" + RESTRICTED_OU, "--sddl=(D;;LCRP;;;AU)")

    bulk_start = time.monotonic()
    for index in range(1, args.bulk + 1):
        name = "u%04d" % index
        add("CN=%s,%s" % (name, BULK_OU), _user_attrs(name, 514))
    result = dict(counts)
    result.update({
        "enabled_user_method": method,
        "restricted_acl_applied": acl_applied,
        "bulk_add_seconds": round(time.monotonic() - bulk_start, 1),
        "seed_seconds": round(time.monotonic() - start, 1),
    })
    print(json.dumps(result))
    return 1 if counts["seed_failed"] > 0 else 0


def _names(entries):
    return sorted(
        attributes["sAMAccountName"][0].decode()
        for _dn, attributes in entries
        if attributes.get("sAMAccountName")
    )


def cmd_probe(args):
    import ldap

    out = {"asserts": {}, "measurements": {}}
    asserts = out["asserts"]
    measures = out["measurements"]

    try:
        conn = _bound(args)
        asserts["ldaps_bind_own_ca"] = True
    except ldap.LDAPError:
        asserts["ldaps_bind_own_ca"] = False
        conn = None

    # Foreign CA: the same server, validated against another CA, must not bind (T-06-12).
    try:
        foreign = _connect(args.uri, args.foreign_ca_file)
        foreign.simple_bind_s(args.bind_dn, _read(args.password_file))
        asserts["ldaps_foreign_ca_refused"] = False
    except ldap.SERVER_DOWN:
        asserts["ldaps_foreign_ca_refused"] = True
    except ldap.LDAPError as exc:
        # A TLS verification failure surfaces as SERVER_DOWN or CONNECT_ERROR; a bind-level error would mean the
        # connection was accepted, which is not a refusal.
        asserts["ldaps_foreign_ca_refused"] = isinstance(exc, (ldap.CONNECT_ERROR, ldap.SERVER_DOWN))

    if conn is None:
        asserts.update({"filter_1941_exact": False, "filter_803_exact": False, "filter_combined_exact": False,
                        "paging_complete": False})
    else:
        user = "(objectClass=user)"
        attrs = ["sAMAccountName"]
        in_chain = paged_search(conn, TREE_OU, "(&%s%s)" % (user, filter_in_chain(GROUP_A)), attrs, 500)
        asserts["filter_1941_exact"] = _names(in_chain) == ["u-direct", "u-nested"]
        disabled = paged_search(conn, TREE_OU, "(&%s%s)" % (user, filter_disabled()), attrs, 500)
        asserts["filter_803_exact"] = _names(disabled) == ["u-disabled"]
        combined = paged_search(
            conn, TREE_OU, "(&%s%s(!%s))" % (user, filter_in_chain(GROUP_A), filter_disabled()), attrs, 500)
        asserts["filter_combined_exact"] = _names(combined) == ["u-direct", "u-nested"]

        # Paging over the whole directory down to the final empty cookie.
        stats = {}
        everything = paged_search(conn, BASE_DN, user, ["objectGUID", "accountExpires"], 500, stats=stats)
        guids = set()
        expires_read = 0
        for _dn, attributes in everything:
            if attributes.get("objectGUID"):
                guids.add(guid_to_str(attributes["objectGUID"][0]))
            if attributes.get("accountExpires"):
                accountexpires_is_never(attributes["accountExpires"][0])
                expires_read += 1
        measures["paging_unique_guids"] = len(guids)
        measures["paging_entries"] = len(everything)
        measures["paging_pages"] = stats["pages"]
        measures["paging_accountexpires_read"] = expires_read
        asserts["paging_complete"] = (
            len(guids) >= args.bulk + 5 and expires_read == len(everything) and stats["pages"] >= 2)

        big = {}
        paged_search(conn, BASE_DN, user, ["objectGUID"], 1000, stats=big)
        measures["first_page_size_at_1000"] = big["first_page"]

        # Bug 15515 control: informational, never asserted.
        try:
            restricted = paged_search(conn, TREE_OU, "(&%s%s)" % (user, filter_in_chain(GROUP_R)), attrs, 500)
            measures["restricted_ou_1941_result"] = "returned %d" % len(restricted)
        except ldap.LDAPError as exc:
            measures["restricted_ou_1941_result"] = "error " + type(exc).__name__
    with open(args.out, "w", encoding="utf-8") as handle:
        json.dump(out, handle, indent=2, sort_keys=True)
        handle.write("\n")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("wait-bind", "seed", "probe"):
        p = sub.add_parser(name)
        p.add_argument("--uri", required=True)
        p.add_argument("--ca-file", required=True)
        p.add_argument("--bind-dn", required=True)
        p.add_argument("--password-file", required=True)
        if name == "wait-bind":
            p.add_argument("--timeout", type=int, default=300)
        if name == "seed":
            p.add_argument("--bulk", type=int, required=True)
            p.add_argument("--samba-tool-cmd", default="")
        if name == "probe":
            p.add_argument("--bulk", type=int, required=True)
            p.add_argument("--foreign-ca-file", required=True)
            p.add_argument("--out", required=True)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return {"wait-bind": cmd_wait_bind, "seed": cmd_seed, "probe": cmd_probe}[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
