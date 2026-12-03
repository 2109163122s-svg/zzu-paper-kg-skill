#!/usr/bin/env bash
# Resolve the skill directory and run one pipeline stage.
#   ./run.sh prepare  [args...]   ./run.sh build [args...]   ./run.sh query [args...]
#   ./run.sh export   [args...]   ./run.sh finalize [args...] ./run.sh all [args...]
#   ./run.sh test     (self-test) ./run.sh verify (self-test + regression, the pre-submission gate)
set -euo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# On MSYS/MinGW (Windows git-bash) `pwd` answers /d/... and a native python.exe then reads that as
# D:\d\...; `pwd -W` gives the D:/... form the interpreter understands. No-op on Linux.
case "$(uname -s 2>/dev/null)" in MINGW*|MSYS*|CYGWIN*) HERE="$(cd "$HERE" && pwd -W)" ;; esac
stage="${1:-all}"; shift || true
case "$stage" in
  prepare)  exec python3 "$HERE/scripts/prepare_case.py" "$@" ;;
  build)    exec python3 "$HERE/scripts/build_graph.py" "$@" ;;
  query)    exec python3 "$HERE/scripts/query_graph.py" "$@" ;;
  export)   exec python3 "$HERE/scripts/export_graph.py" "$@" ;;
  finalize) exec python3 "$HERE/scripts/finalize.py" "$@" ;;
  extract)  exec python3 "$HERE/scripts/heuristic_extract.py" "$@" ;;
  test|verify)
    if [[ ! -f "$HERE/tests/selftest.py" || ! -f "$HERE/tests/regression/regression.py" ]]; then
      echo "Development tests are not included in the runtime Skill; run them from the source repository." >&2
      exit 2
    fi
    if [[ "$stage" == "test" ]]; then
      exec python3 "$HERE/tests/selftest.py"
    fi
    python3 "$HERE/tests/selftest.py" && exec python3 "$HERE/tests/regression/regression.py"
    ;;
  all)      exec python3 "$HERE/scripts/run_all.py" "$@" ;;
  *) echo "usage: $0 {prepare|build|query|export|finalize|extract|test|verify|all} [args...]" >&2; exit 2 ;;
esac
