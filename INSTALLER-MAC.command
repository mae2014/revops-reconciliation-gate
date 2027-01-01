#!/bin/bash
# Double-click installer for macOS: find a recent Python, then put Gate and its icon in this account.
cd "$(dirname "$0")" || exit 1
export PYTHONDONTWRITEBYTECODE=1

# /usr/bin/python3 is never tried: on a new Mac it opens an unrelated installer.
folders="${ONBOARDING_PYTHON_FOLDERS-/opt/homebrew/bin /usr/local/bin /Library/Frameworks/Python.framework/Versions/*/bin}"
find_python() {
  local folder version candidate
  for folder in $folders; do
    for version in 3.14 3.13 3.12 3.11 3; do
      candidate="$folder/python$version"
      if [ -x "$candidate" ] && usable "$candidate"; then echo "$candidate"; return 0; fi
    done
  done
  candidate="$(command -v python3)"
  if [ -n "$candidate" ] && [ "$candidate" != /usr/bin/python3 ] && usable "$candidate"; then
    echo "$candidate"; return 0
  fi
  return 1
}

# A Python can be recent and broken: after an update of Homebrew, pyexpat, which reads Excel files, may not load.
usable() { "$1" -c 'import sys, pyexpat; sys.exit(sys.version_info < (3, 11))' </dev/null >/dev/null 2>&1; }

if python="$(find_python)"; then
  "$python" -m local_app installer
  status=$?
  if [ "$status" -eq 0 ] && [ -z "$GATE_NO_OPEN" ]; then open "$HOME/Applications/Reconciliation Gate.app"; fi
else
  echo "Il manque un programme gratuit sur ce Mac : Python, version 3.11 ou plus récente, en bon état."
  echo "1. Téléchargez-le sur https://www.python.org/downloads/"
  echo "2. Ouvrez le fichier téléchargé et suivez les étapes."
  echo "3. Double-cliquez de nouveau sur INSTALLER-MAC."
  status=1
fi
echo
echo "Vous pouvez fermer cette fenêtre."
exit "$status"
