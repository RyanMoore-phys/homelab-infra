#!/usr/bin/env python3
"""Render every shell-script template in the roles and shellcheck the result.

A role's script is a Jinja template, so neither shellcheck nor ansible-lint
reads it as a script. Shell syntax can also break Jinja: `${#array[@]}` opens
a Jinja comment, and the template then fails only when deployed (found
2026-11-24). This renders each template whose first line is a shell shebang,
with every variable replaced by a placeholder, fails on any template error,
and runs shellcheck on what comes out.

Usage: scripts/check-script-templates.py   (needs jinja2, from the venv)
"""
import pathlib
import subprocess
import sys
import tempfile

import jinja2

ROOT = pathlib.Path(__file__).resolve().parent.parent


class Placeholder(jinja2.Undefined):
    """Any variable renders as 1 (valid in any shell context, arithmetic included)."""

    def __str__(self):
        return "1"

    def __iter__(self):
        return iter(())

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return self

    __getitem__ = __getattr__

    def __call__(self, *args, **kwargs):
        return self


def main():
    env = jinja2.Environment(undefined=Placeholder, keep_trailing_newline=True)
    for name in ("b64decode", "trim", "basename", "regex_replace", "urlsplit", "to_json"):
        env.filters[name] = lambda value, *a, **k: Placeholder()
    templates = sorted(
        p for p in ROOT.glob("roles/*/templates/*.j2")
        if p.read_text(encoding="utf-8").startswith(("#!/bin/bash", "#!/bin/sh"))
    )
    if not templates:
        print("check-script-templates: no shell templates found")
        return 1
    failed = False
    with tempfile.TemporaryDirectory() as out:
        rendered = []
        for path in templates:
            rel = path.relative_to(ROOT)
            try:
                text = env.from_string(path.read_text(encoding="utf-8")).render()
            except jinja2.TemplateError as e:
                print(f"{rel}: template error: {e}")
                failed = True
                continue
            target = pathlib.Path(out) / str(rel).replace("/", "__").removesuffix(".j2")
            target.write_text(text, encoding="utf-8")
            rendered.append((rel, target))
        if rendered:
            result = subprocess.run(["shellcheck", *[str(t) for _, t in rendered]],
                                    capture_output=True, text=True, check=False)
            if result.returncode != 0:
                report = result.stdout
                for rel, tmp in rendered:
                    report = report.replace(str(tmp), str(rel))
                print(report)
                failed = True
    print(f"check-script-templates: {len(templates)} templates, {'FAILED' if failed else 'clean'}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
