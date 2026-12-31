#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
export TZ=Asia/Shanghai
export PYTHONDONTWRITEBYTECODE=1
app="$HOME/.local/share/reginsight"
envdir="$app/venv"
mkdir -p "$app"
ready() {
    curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8786/health 2>/dev/null | grep -q 'RegInsight-Studio'
}
if ready; then
    echo "RegInsight is already running on 8786."
    exit 0
fi
if [[ ! -x "$envdir/bin/python" ]]; then
    python3 -m venv "$envdir"
fi
if ! cmp -s requirements.txt "$app/installed.txt"; then
    "$envdir/bin/python" -m pip install --disable-pip-version-check -q -r requirements.txt
    cp requirements.txt "$app/installed.txt"
fi
if [[ ! -s "模拟资料库/RegLens-模拟监管处罚.sqlite3" || ! -s "模拟资料库/RegLens-模拟监管处罚.csv" ]]; then
    "$envdir/bin/python" -B -m workbench.reglens_sample --day 2026-12-25
fi
nohup "$envdir/bin/python" -B -m workbench >"$app/server.log" 2>&1 </dev/null &
pid=$!
for step in {1..30}; do
    if ready; then
        echo "RegInsight ready. Open private port 8786 in your browser."
        exit 0
    fi
    kill -0 "$pid" 2>/dev/null || break
    sleep 1
done
echo "RegInsight startup failed. See $app/server.log." >&2
exit 1
