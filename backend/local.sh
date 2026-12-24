#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
umask 077
BASE="$PWD/backend/.local"
mkdir -p "$BASE"
export PATH="$PWD/backend/.venv/bin:$BASE/pg/bin:$PATH"
if { [ "$1" = init ] || [ "$1" = configure ]; } && [ ! -e backend/.env ];then
 sed -e "s/^GL_DB_PASSWORD=.*/GL_DB_PASSWORD=$(openssl rand -hex 24)/" -e "s/^GL_DEMO_PASSWORD=.*/GL_DEMO_PASSWORD=$(openssl rand -hex 14)/" backend/.env.example >backend/.env
fi
set -a
. backend/.env
set +a
export GL_ENV="${GL_TARGET:-development}"
if [ "$GL_ENV" = test ];then
 export GL_ORIGIN=http://127.0.0.1:5197 GL_API_PORT=8197
elif [ "$GL_ORIGIN" = http://127.0.0.1:5173 ];then
 # Upgrade the original local default without rewriting the private settings file.
 export GL_ORIGIN=http://127.0.0.1:5179
fi
case "$GL_ENV" in development|test) ;; *) exit 2;; esac
export PYTHONPATH="$PWD"
case "$1" in
configure) exit 0 ;;
init|start)
 if [ ! -e "$BASE/cluster/PG_VERSION" ];then
   test "$1" = init
   printf '%s\n' "$GL_DB_PASSWORD" | initdb -D "$BASE/cluster" --username=green --pwfile=/dev/stdin --auth=scram-sha-256 --locale=C -E UTF8
 fi
 if ! pg_ctl -D "$BASE/cluster" status >/dev/null;then
   pg_ctl -D "$BASE/cluster" -l "$BASE/postgres.log" -o "-p $GL_PORT -k '' -h 127.0.0.1" -w start
 fi
 python -m backend.bootstrap
 ;;
stop) pg_ctl -D "$BASE/cluster" -m fast -w stop ;;
migrate) alembic -c backend/alembic.ini upgrade head ;;
seed) python -m backend.seed ;;
api) exec uvicorn backend.app.main:app --host 127.0.0.1 --port "${GL_API_PORT:-8187}" --no-access-log ;;
worker) shift; exec python -m backend.app.worker "$@" ;;
demo) shift; exec python -m backend.demo "$@" ;;
test) export GL_ENV=test COVERAGE_FILE="$PWD/backend/.coverage"; alembic -c backend/alembic.ini upgrade head; coverage run --branch --source=backend.app -m pytest backend/tests -q; coverage report ;;
run) shift; exec "$@" ;;
*) echo 'init start stop migrate seed api worker demo test run'; exit 1;;
esac
