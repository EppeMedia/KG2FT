#!/usr/bin/env bash

echo "Capella2FT v0.1"

# Find the project directory, also when this script is called through a symlink
script="${BASH_SOURCE[0]}"
while [ -L "$script" ]; do
    link_dir="$(cd -P "$(dirname "$script")" && pwd)"
    script="$(readlink "$script")"
    [[ "$script" != /* ]] && script="$link_dir/$script"
done
PROJECT_DIR="$(cd -P "$(dirname "$script")" && pwd)"

# Load machine-specific settings (see .env.example)
if [ -f "$PROJECT_DIR/.env" ]; then
    set -a
    source "$PROJECT_DIR/.env"
    set +a
fi

# Applications started from the macOS GUI (like Capella) don't have Homebrew on their PATH
if ! command -v dot > /dev/null 2>&1; then
    for dir in /opt/homebrew/bin /usr/local/bin; do
        [ -x "$dir/dot" ] && PATH="$dir:$PATH"
    done
fi

activate_venv() {
    if [ -f "$1/.venv/bin/activate" ]; then
        source "$1/.venv/bin/activate"
    elif [ -f "$1/.venv/Scripts/activate" ]; then # Windows (Git Bash)
        source "$1/.venv/Scripts/activate"
    else
        echo "No virtual environment found in $1/.venv" >&2
        exit 1
    fi
}

activate_venv "$PROJECT_DIR"
python "$PROJECT_DIR/capella2ft.py" "$@" > /dev/null 2>&1

# call query solver
if [ ! -d "$BFL_SOLVER_DIR/src" ]; then
    echo "BFL query solver not found. Set BFL_SOLVER_DIR in $PROJECT_DIR/.env (see .env.example)." >&2
    exit 1
fi
activate_venv "$BFL_SOLVER_DIR"
cd "$BFL_SOLVER_DIR/src" || exit 1

find "$PROJECT_DIR/out/" -type f -name "*.bfl" -print0 | while IFS= read -r -d '' file; do
    python run_bfl.py "$file"
done

echo "Done!"
