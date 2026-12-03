#!/usr/bin/env python3
"""Example drift gate (DOC-02): examples/inventory must stay valid against the role interfaces.

Rules:
- every xvpn_* key in the example inventory YAML must be an option of some roles/*/meta/argument_specs.yml
  entrypoint or appear as a word in playbooks/*.yml (play-level variables);
- every vault_* key of vault.yml.example must be referenced in a {{ ... }} of another example file and its value must
  be a placeholder (<...>, CHANGE_ME in any case, or empty).
"""
import pathlib
import re
import sys

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
PLACEHOLDER = re.compile(r"^(<[^<>]*>|change_me)$", re.IGNORECASE)


def _load(path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _walk_keys(node):
    if isinstance(node, dict):
        for key, value in node.items():
            yield key
            yield from _walk_keys(value)
    elif isinstance(node, list):
        for item in node:
            yield from _walk_keys(item)


def example_files(root):
    base = pathlib.Path(root) / "examples" / "inventory"
    files = sorted(base.rglob("*.yml")) + sorted(base.rglob("*.yaml"))
    vault = base / "vault.yml.example"
    return files, vault


def collect_example_keys(root):
    """Return {key: path} of every xvpn_* key in the example inventory files."""
    files, vault = example_files(root)
    found = {}
    for path in files + ([vault] if vault.exists() else []):
        for key in _walk_keys(_load(path)):
            if isinstance(key, str) and key.startswith("xvpn_"):
                found.setdefault(key, path)
    return found


def collect_spec_keys(root):
    keys = set()
    for path in pathlib.Path(root).glob("roles/*/meta/argument_specs.yml"):
        for entry in (_load(path) or {}).get("argument_specs", {}).values():
            keys.update((entry.get("options") or {}).keys())
    return keys


def collect_playbook_text(root):
    return "\n".join(p.read_text(encoding="utf-8") for p in sorted(pathlib.Path(root).glob("playbooks/*.yml")))


def collect_playbook_keys(root):
    return set(re.findall(r"\bxvpn_[a-z0-9_]+\b", collect_playbook_text(root)))


def check(root):
    root = pathlib.Path(root)
    errors = []
    allowed = collect_spec_keys(root) | collect_playbook_keys(root)
    for key, path in sorted(collect_example_keys(root).items()):
        if key not in allowed:
            errors.append(f"{path.relative_to(root)}: {key} is not an argument_specs option or a playbook variable")
    files, vault = example_files(root)
    if vault.exists():
        others = "\n".join(p.read_text(encoding="utf-8") for p in files)
        data = _load(vault) or {}
        for key, value in sorted(data.items()):
            if not str(key).startswith("vault_"):
                continue
            rel = vault.relative_to(root)
            if not re.search(r"\{\{[^}]*\b" + re.escape(key) + r"\b", others):
                errors.append(f"{rel}: {key} is not referenced by any other example file")
            text = "" if value is None else str(value).strip()
            if text and not PLACEHOLDER.match(text):
                errors.append(f"{rel}: {key} value is not a placeholder")
    return errors


def main():
    errors = check(ROOT)
    for line in errors:
        print(f"check_examples: {line}", file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
