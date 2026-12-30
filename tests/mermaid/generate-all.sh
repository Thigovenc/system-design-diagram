#!/usr/bin/env bash
# Writes every Mermaid output the generator can make for the example specs into $1:
# flowcharts, sequence diagrams and architecture diagrams with icons.
set -euo pipefail
OUT="${1:?output folder}"; mkdir -p "$OUT"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
GEN="$ROOT/system-design-diagram/scripts/diagram_gen.py"
for spec in "$ROOT"/system-design-diagram/assets/example-*.json "$ROOT"/examples/*.json; do
  name="$(basename "$spec" .json)"
  python3 "$GEN" "$spec" -o "$OUT/$name" --only mermaid >/dev/null
  if ! grep -q '"type": *"sequence"' "$spec"; then
    python3 "$GEN" "$spec" -o "$OUT/$name" --only icons >/dev/null 2>&1
    python3 "$GEN" "$spec" -o "$OUT/$name-builtin" --only icons --icons builtin >/dev/null 2>&1
  fi
done
for f in "$ROOT"/evals/fixtures/docker-compose.yml "$ROOT"/evals/fixtures/k8s/shop.yaml "$ROOT"/evals/fixtures/terraform/show.json; do
  name="import-$(basename "$(dirname "$f")")-$(basename "$f" | cut -d. -f1)"
  python3 "$ROOT/system-design-diagram/scripts/import_spec.py" "$f" -o "$OUT/$name.json" >/dev/null 2>&1
  python3 "$GEN" "$OUT/$name.json" -o "$OUT/$name" --only mermaid >/dev/null
done
ls "$OUT"/*.mmd | wc -l
