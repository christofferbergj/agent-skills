#!/usr/bin/env bash
#
# Runs every repository gate: formatting, skill discovery, catalog and
# provenance validation, every Python, Node, and Bun test suite, TypeScript
# type checks, whitespace, and secrets. mise.toml pins the tools it needs.
# Test suites and type-checked folders are discovered from tracked files, so a
# new one runs without editing this script.
#
# The gates run in three lanes at once. A lane stops at its first failure and the
# others finish. Each lane's output prints whole, in the order of `lanes`.

set -euo pipefail
cd "$(git rev-parse --show-toplevel)"

# The Node tests start thousands of short processes that load TypeScript, and
# without a cache each one compiles it again. This is Node's own default folder.
export NODE_COMPILE_CACHE="${NODE_COMPILE_CACHE:-${TMPDIR:-/tmp}/node-compile-cache}"

step() { printf '\n== %s\n' "$1"; }

# Runs a command quietly and prints its output only when it fails.
quiet() {
  local output
  output=$("$@" 2>&1) || { printf '%s\n' "$output"; return 1; }
}

static_lane() {
  step format
  quiet pnpm -s fmt:check

  step "skill discovery"
  quiet npx -y skills@latest add . --list

  step "catalog and provenance"
  quiet python3 skills/agents/maintain-skills/scripts/catalog.py --root . validate

  # Each zero-dependency TypeScript scripts folder carries its own tsconfig.json.
  # Pstack's runtime and statechart have dependencies and check themselves.
  local config
  for config in $(git ls-files 'skills/*/scripts/tsconfig.json' \
    ':!:skills/agents/pstack-mode/**' ':!:skills/engineering/statechart/**'); do
    step "typecheck: $(dirname "$config")"
    pnpm -s exec tsc -p "$config"
  done

  step "pstack-mode: bun test and typecheck"
  local runtime
  runtime=$(bun skills/agents/pstack-mode/scripts/bootstrap.ts --print-runtime | tail -1)
  # macOS's Bash 3.2 doesn't stop on a failure inside this subshell by itself.
  (cd "$runtime" && bun test && bun run typecheck) || return 1

  step whitespace
  # Diffing against the empty tree checks every tracked file as it is on disk.
  git diff --check "$(git hash-object -t tree /dev/null)"

  step secrets
  gitleaks dir . --redact --no-banner
}

python_lane() {
  local suite
  for suite in $(git ls-files 'skills/*/test_*.py' 'scripts/tests/test_*.py' | xargs -n1 dirname | sort -u); do
    step "python: $suite"
    python3 -m unittest discover -s "$suite"
  done
}

# Statechart's suite is upstream's and needs fast-check, and TLC with Java for
# most cases; its UPSTREAM.md says how to run it.
node_lane() {
  local node_tests
  node_tests=$(git ls-files 'skills/*.test.ts' ':!:skills/agents/pstack-mode/**' \
    ':!:skills/engineering/statechart/scripts/**')
  step "node: $(echo "$node_tests" | wc -l | tr -d ' ') test files"
  node --test $node_tests
}

lanes=(static python node)
pids=()
logs=$(mktemp -d)

# Stops every lane still running, however this script ends. An interrupt lets
# the tests clean up the processes they started; what remains is killed.
stop_lanes() {
  trap '' HUP INT TERM
  local pid try
  for pid in $(jobs -p); do
    kill -INT -- "-$pid" 2>/dev/null || continue
    for try in {1..50}; do
      kill -0 -- "-$pid" 2>/dev/null || break
      sleep 0.1
    done
    kill -KILL -- "-$pid" 2>/dev/null || true
  done
  rm -rf "$logs"
}
trap stop_lanes EXIT
trap 'exit 130' HUP INT TERM

set -m # gives each lane a process group, which stop_lanes signals
for lane in "${lanes[@]}"; do
  "${lane}_lane" >"$logs/$lane" 2>&1 </dev/null &
  pids+=($!)
done
set +m

failed=()
for i in "${!lanes[@]}"; do
  wait "${pids[$i]}" || failed+=("${lanes[$i]}")
  cat "$logs/${lanes[$i]}"
done

if ((${#failed[@]})); then
  printf '\nFailed: %s\n' "${failed[*]}"
  exit 1
fi
printf '\nAll checks passed.\n'
