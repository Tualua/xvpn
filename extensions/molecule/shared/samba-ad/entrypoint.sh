#!/bin/bash
# Samba AD DC test fixture entry point (Phase 6 spike, D-14). Provisions once, then runs samba in the foreground.
#
# Built to run rootless without added capabilities (D-16): root inside the user namespace cannot write security.*
# xattrs, so the ACL and extended attributes are kept in a tdb (`posix:eadb`, `vfs objects = acl_xattr xattr_tdb`).
# Attempt 3: the s3fs file server needs security.* xattrs (attempts 1 and 2 panicked in smbd with the xattrs missing), so
# the fixture uses the ntvfs provision path, whose documented tdb mode is --use-xattrs=no plus posix:eadb. Only the file
# server of the fixture is affected; the LDAP/KDC side under test is the same.
# That is a fixture-only workaround for a throwaway test DC; it never appears in a role or in a product unit.
# The admin password comes from a file mounted at run time; nothing secret is in the repository.
set -euo pipefail

PASSFILE=/run/xvpn-samba/admin-password
PRIVATE=/var/lib/samba/private

[ -r "$PASSFILE" ] || { echo "xvpn-samba: admin password file $PASSFILE is missing" >&2; exit 1; }

if [ ! -f "$PRIVATE/sam.ldb" ]; then
    rm -f /etc/samba/smb.conf
    start=$(date +%s)
    echo "xvpn-samba: provision start"
    if ! samba-tool domain provision -d 3 \
        --use-rfc2307 \
        --use-ntvfs \
        --use-xattrs=no \
        --realm "$XVPN_SAMBA_REALM" \
        --domain "$XVPN_SAMBA_DOMAIN" \
        --server-role dc \
        --dns-backend SAMBA_INTERNAL \
        --adminpass "$(cat "$PASSFILE")" \
        --option="posix:eadb = $PRIVATE/eadb.tdb" 2>&1; then
        echo "xvpn-samba: provision failed seconds=$(( $(date +%s) - start ))"
        exit 1
    fi
    echo "xvpn-samba: provision done seconds=$(( $(date +%s) - start ))"
fi

# samba creates private/tls/{ca,cert,key}.pem at its first start; hand the CA out on a readable path once it exists.
(
    for _ in $(seq 1 120); do
        if [ -s "$PRIVATE/tls/ca.pem" ]; then
            install -m 0644 "$PRIVATE/tls/ca.pem" /var/lib/samba/xvpn-ca.pem
            echo "xvpn-samba: ca published"
            exit 0
        fi
        sleep 1
    done
    echo "xvpn-samba: no tls/ca.pem after 120 s" >&2
) &

exec samba -i --debug-stdout
