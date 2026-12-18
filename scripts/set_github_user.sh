#!/bin/zsh
# Replace the YOUR-USERNAME placeholder everywhere. Usage: ./scripts/set_github_user.sh my-github-name
set -euo pipefail
cd "$(dirname "$0")/.."
[ $# -eq 1 ] && [[ "$1" =~ '^[A-Za-z0-9-]+$' ]] || { echo "Usage: $0 <github-username>"; exit 1; }
for f in README.md wrapped/cards/render.py; do
  sed -i '' "s/YOUR-USERNAME/$1/g" "$f"
done
echo "Updated. Now rebuild: ./scripts/build_mac.sh and regenerate examples: .venv/bin/python -m wrapped.cards.examples"
grep -rn "YOUR-USERNAME" README.md wrapped || echo "No placeholders left."
