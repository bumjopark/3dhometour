#!/usr/bin/env bash
# Select the pinned project runtime for this command and all its child processes.
set -euo pipefail
project_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
node_version=$(cat "$project_root/.nvmrc")
runtime_bin="$project_root/.tools/node-v${node_version}-linux-$(uname -m | sed 's/x86_64/x64/;s/aarch64/arm64/')/bin"
if [[ -x "$runtime_bin/node" ]]; then
  export PATH="$runtime_bin:$PATH"
fi
if [[ "$(node --version)" != "v$node_version" ]]; then
  printf 'Roomtour requires Node.js %s. Install the pinned runtime or run nvm use.\n' "$node_version" >&2
  exit 1
fi
# Python Playwright otherwise starts its bundled Node independently of PATH.
export PLAYWRIGHT_NODEJS_PATH="$(command -v node)"
if [[ $# -eq 0 ]]; then
  printf 'Usage: scripts/with-node.sh <command> [arguments...]\n' >&2
  exit 2
fi
exec "$@"
