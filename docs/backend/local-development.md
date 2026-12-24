# Local development

Run from the repository root. Use only synthetic fixtures. Tested on Apple silicon with Python 3.13.5. The API needs its own virtual environment. For the host worker, reuse the installed [OCR interpreter and models](../portfolio/setup.md) or provision them once using that guide. A worker without the required interpreter fails the job explicitly.

## First installation

```sh
python3.13 -m venv backend/.venv
backend/.venv/bin/python -m pip install -r backend/requirements.txt
backend/.venv/bin/python -m pip check
sh backend/build-postgres.sh
backend/local.sh init
backend/local.sh migrate
backend/local.sh seed
```

The tested fallback compiles PostgreSQL 17.12 under backend/.local after checking the upstream archive digest. It needs a compiler, make, bison, flex, curl, tar and shasum. No system service is installed. The [private cluster](https://www.postgresql.org/docs/17/app-initdb.html) uses SCRAM, loopback port 55483 and no Unix socket. The bootstrap checks the server data directory before creating green_development and green_test. If the port is occupied, change GL_PORT in backend/.env before initialization. Never point this at an existing database.

The configure step (implicit in init) creates an ignored mode-600 backend/.env only when absent. Use its generated GL_DEMO_PASSWORD privately for the local accounts. GL_DEMO=1 enables seeding. GL_TARGET=test selects the separate database and storage directory. The fixture directory includes six Avery originals and one image-only derivative copied from the existing Avery blind inputs. It contains no labels or predictions.

## Alternative PostgreSQL container

Use this **instead of** the host build and init on a fresh setup. Keep the worker on the host. The [Compose](https://docs.docker.com/compose/how-tos/startup-order/) configuration passed static validation here. No local Docker daemon was available to execute it.

```sh
backend/local.sh configure
docker-compose --env-file backend/.env -f backend/compose.yaml up -d --wait
backend/local.sh migrate
backend/local.sh seed
```

The SQL initializer runs on a new volume. Keep each database paired with its own originals directory and configuration. Use `docker-compose --env-file backend/.env -f backend/compose.yaml stop` to stop the container.

## Daily workflow

```sh
backend/local.sh start                 # host cluster only
backend/local.sh api                   # terminal 1
backend/local.sh worker                # terminal 2
curl -fsS http://127.0.0.1:8187/api/v1/ready
open http://127.0.0.1:8187/docs
backend/local.sh demo                  # terminal 3, first run
backend/local.sh demo --scan
backend/local.sh test
```

Interrupt the worker and API with Ctrl-C, then use `backend/local.sh stop` for the host cluster. Restart them and run `backend/local.sh demo --check`. A normal restart preserves originals, database records and the comparison snapshot. The script never resets the database. A previously submitted job can be processed individually with `backend/local.sh worker --once`.
