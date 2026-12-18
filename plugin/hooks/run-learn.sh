#!/bin/sh
# Runs `learn hook <event>`. Claude Code opened from the Dock or a launcher often lacks pipx's bin
# folder on PATH, so look in the usual places too. Always exits 0: a hook must not fail the session.

event="$1"

find_learn() {
    command -v learn && return
    for dir in "${PIPX_BIN_DIR:-}" "$HOME/.local/bin" /opt/homebrew/bin /usr/local/bin; do
        if [ -n "$dir" ] && [ -x "$dir/learn" ]; then
            printf '%s\n' "$dir/learn"
            return
        fi
    done
}

opted_in() {
    root=$(git rev-parse --show-toplevel 2>/dev/null) && [ -d "$root/.learn" ]
}

learn_bin=$(find_learn)

if [ -z "$learn_bin" ]; then
    if [ "$event" = "session-start" ] && opted_in; then
        printf '%s\n' '{"systemMessage": "Learnback: capture is off because the learn command was not found. Install it with: pipx install git+https://github.com/AniketIndulkar/learnback"}'
    fi
    exit 0
fi

# Claude also runs `learn log` itself, so make the command available to its Bash tool.
if [ "$event" = "session-start" ] && [ -n "${CLAUDE_ENV_FILE:-}" ] \
    && ! command -v learn >/dev/null && opted_in; then
    quoted=$(dirname "$learn_bin" | sed "s/'/'\\\\''/g")
    printf "export PATH=\"\$PATH\":'%s'\n" "$quoted" >>"$CLAUDE_ENV_FILE"
fi

"$learn_bin" hook "$event"
exit 0
