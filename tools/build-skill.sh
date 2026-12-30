#!/usr/bin/env bash
# Packages the skill as dist/system-design-diagram.skill (a zip with the skill folder at
# the top), the file Claude apps accept as an uploaded skill, plus a SHA-256 checksum.
#   tools/build-skill.sh
set -euo pipefail
cd "$(dirname "$0")/.."
rm -rf dist && mkdir -p dist
python3 - <<'PY'
import os, zipfile
root = "system-design-diagram"
skip_dirs = {"__pycache__", "node_modules"}
with zipfile.ZipFile("dist/system-design-diagram.skill", "w", zipfile.ZIP_DEFLATED) as z:
    for d, dirs, files in os.walk(root):
        dirs[:] = sorted(x for x in dirs if x not in skip_dirs and not x.startswith("."))
        for f in sorted(files):
            if f.endswith((".pyc", ".DS_Store")):
                continue
            p = os.path.join(d, f)
            z.write(p, p)
names = zipfile.ZipFile("dist/system-design-diagram.skill").namelist()
assert f"{root}/SKILL.md" in names, "SKILL.md missing from the package"
print(f"dist/system-design-diagram.skill: {len(names)} files")
PY
(cd dist && sha256sum system-design-diagram.skill > system-design-diagram.skill.sha256)
cat dist/system-design-diagram.skill.sha256
