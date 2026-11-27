#!/usr/bin/env bash
# workbench-doctor -- what I have installed of the workbench (generic, without the project's stack)
# Usage:  bash workbench-doctor.sh
set +e

line() { printf '  %-20s %s\n' "$1" "$2"; }

probe() { # $1 = label, $2 = binary, $3.. = version command
  local label="$1"; local bin="$2"; shift 2
  if command -v "$bin" >/dev/null 2>&1; then
    line "$label" "OK   $("$@" 2>/dev/null | head -n1)"
  else
    line "$label" "MISSING ('$bin' is not on PATH)"
  fi
}

windows_shell() {
  case "$(uname -s 2>/dev/null)" in
    MINGW*|MSYS*|CYGWIN*) return 0 ;;
  esac
  [ "${OS:-}" = "Windows_NT" ]
}

python_candidate() {
  local command="$1" version major minor
  shift
  command -v "$command" >/dev/null 2>&1 || return 1
  version="$("$command" "$@" --version 2>&1)" || return 1
  if [[ "$version" =~ Python[[:space:]]+([0-9]+)\.([0-9]+) ]]; then
    major="${BASH_REMATCH[1]}"; minor="${BASH_REMATCH[2]}"
    if [ "$major" -gt 3 ] || { [ "$major" -eq 3 ] && [ "$minor" -ge 8 ]; }; then
      PYTHON_COMMAND="$command${*:+ $*}"
      PYTHON_VERSION="$version"
      return 0
    fi
  fi
  return 1
}

find_python() {
  if windows_shell; then
    python_candidate python || python_candidate py -3
  else
    python_candidate python3 || python_candidate python
  fi
}
KITDIR="$(cd "$(dirname "$0")" && pwd)"

echo "=== Workbench doctor ==="
if [ -f "$KITDIR/VERSION" ]; then line "uscha-kit" "$(cat "$KITDIR/VERSION")"; else line "uscha-kit" "VERSION not found"; fi

echo "--- tools ---"
probe "Claude Code"      claude  claude --version
if find_python; then
  line "Python 3.8+" "OK   $PYTHON_VERSION ($PYTHON_COMMAND)"
else
  line "Python 3.8+" "MISSING (needs a usable Python >=3.8 on PATH)"
fi
probe "git"              git     git --version
probe "GitHub CLI (opc)" gh      gh --version
probe "Node (npm only)"  node    node --version

echo "--- skills in ~/.claude/skills ---"
SK="$HOME/.claude/skills"
SOURCE_SKILLS="$KITDIR/.claude/skills"
if [ -d "$SK" ]; then
  SKILL_COUNT=0
  for source_skill in "$SOURCE_SKILLS"/uscha-*; do
    [ -d "$source_skill" ] || continue
    SKILL_COUNT=$((SKILL_COUNT+1))
    skill_name="$(basename "$source_skill")"
    if [ -e "$SK/$skill_name/SKILL.md" ] || [ -e "$SK/$skill_name.md" ]; then
      line "$skill_name" "OK"
    else
      line "$skill_name" "—"
    fi
  done
  [ "$SKILL_COUNT" -gt 0 ] || echo "  (no uscha-* skills in the kit source)"
else
  echo "  ($SK does not exist -- you have not installed global skills yet)"
fi

echo "--- Claude Code native health ---"
if command -v claude >/dev/null 2>&1; then
  echo "  run:  claude doctor   ·   claude whoami"
else
  echo "  Claude Code not installed (see WORKBENCH.md section 2)"
fi
echo "=== end ==="
