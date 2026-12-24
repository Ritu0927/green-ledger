#!/bin/sh
# Stop only services this launcher owns.
set -eu
cd "$(dirname "$0")/.."
owned=no
if ! backend/.local/pg/bin/pg_ctl -D backend/.local/cluster status >/dev/null 2>&1; then owned=yes; fi
if curl -s -o /dev/null http://127.0.0.1:8187/api/v1/health;then echo "Port 8187 in use. Stop your existing API first.";exit 1;fi
backend/local.sh start
cleanup(){
 trap - EXIT INT TERM
 for pid in ${web:-} ${api:-} ${worker:-}; do kill -TERM "$pid" 2>/dev/null || true; done
 wait || true
 if [ "$owned" = yes ];then backend/local.sh stop;fi
}
trap cleanup EXIT
trap 'exit 0' INT TERM
backend/local.sh migrate
backend/local.sh seed
backend/local.sh run python -c 'from backend.seed import seed;seed(["studio","scans"])'
backend/local.sh api & api=$!
backend/local.sh worker & worker=$!
if curl -s http://127.0.0.1:5179/ | grep -q '<title>Green Ledger</title>';then
 echo "Reusing Green Ledger at http://127.0.0.1:5179. Check that it is in live mode."
else
 VITE_DATA_MODE=live node node_modules/vite/bin/vite.js --strictPort & web=$!
fi
while kill -0 "$api" && kill -0 "$worker"; do
 if [ -n "${web:-}" ]; then kill -0 "$web" || exit 1;fi
 sleep 2
done
