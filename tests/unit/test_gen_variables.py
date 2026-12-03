# Copyright (c) xvpn.remnawave contributors
# GNU General Public License v3.0+ (see LICENSE or https://www.gnu.org/licenses/gpl-3.0.txt)
import contextlib
import io
import pathlib
import tempfile
import unittest

from scripts import gen_variables as gv


def make_root(spec_text, defaults_text="---\n"):
    tmp = tempfile.TemporaryDirectory()
    root = pathlib.Path(tmp.name)
    (root / "roles" / "demo" / "meta").mkdir(parents=True)
    (root / "roles" / "demo" / "defaults").mkdir(parents=True)
    (root / "roles" / "demo" / "meta" / "argument_specs.yml").write_text(spec_text)
    (root / "roles" / "demo" / "defaults" / "main.yml").write_text(defaults_text)
    return tmp, root


SPEC = """---
argument_specs:
  zeta:
    short_description: Second entrypoint
    options: {}
  main:
    short_description: Demo
    options:
      demo_b:
        description: Pipe | here, C(x) value
          on two lines.
        type: list
        elements: str
        default: [a, b]
      demo_a:
        description: Plain.
        type: int
        default: 7
"""


class GenVariablesTest(unittest.TestCase):
    def test_row_rendered(self):
        tmp, root = make_root(SPEC)
        with tmp:
            text = gv.render(root)
        self.assertIn("| `demo_a` | int | no | `7` | Plain. |", text)

    def test_escape_and_join(self):
        tmp, root = make_root(SPEC)
        with tmp:
            text = gv.render(root)
        self.assertIn("Pipe \\| here, `x` value on two lines.", text)
        self.assertIn("list of str", text)

    def test_sorted_and_deterministic(self):
        tmp, root = make_root(SPEC)
        with tmp:
            first = gv.render(root)
            second = gv.render(root)
        self.assertEqual(first, second)
        self.assertLess(first.index("demo_a"), first.index("demo_b"))
        self.assertLess(first.index("demo: main"), first.index("demo: zeta"))

    def test_undocumented_default_fails(self):
        tmp, root = make_root(SPEC, "---\ndemo_a: 1\ndemo_missing: 2\n")
        with tmp:
            errors = gv.undocumented(root)
            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                code = gv.main(["--root", str(root), "--output", str(root / "out.md")])
        self.assertEqual(len(errors), 1)
        self.assertEqual(code, 1)
        for part in ("demo_missing", "role demo", "roles/demo/defaults/main.yml"):
            self.assertIn(part, err.getvalue())

    def test_check_mode(self):
        tmp, root = make_root(SPEC)
        with tmp:
            out = root / "out.md"
            self.assertEqual(gv.main(["--root", str(root), "--output", str(out)]), 0)
            self.assertEqual(gv.main(["--root", str(root), "--output", str(out), "--check"]), 0)
            out.write_text(out.read_text() + "drift\n")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(gv.main(["--root", str(root), "--output", str(out), "--check"]), 1)


if __name__ == "__main__":
    unittest.main()
