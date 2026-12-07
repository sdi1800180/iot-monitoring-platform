# skrFieldWatch

**skrFieldWatch** is an IoT environmental monitoring platform that demonstrates how sensor readings become risk events and user alerts. Simulated sensors publish temperature, smoke, gas, and UV readings over MQTT; a Python/FastAPI backend evaluates them against explicit risk rules, stores medium- and high-risk events in MySQL, and sends MQTT alerts to registered users with their distance from the reporting sensor. A React/TypeScript dashboard displays the latest readings, user locations, and event history, while Docker Compose brings up the application and its supporting services together.

This project reimplements and extends a university team project originally built with Java/Spring Boot and Android simulators. It uses synthetic data and coursework risk rules to demonstrate the complete data flow; it is not a validated environmental safety system.

## Run with Docker Compose

Requires Docker Desktop. From the repository root:

```sh
cp -n .env.example .env
docker compose up --build -d --wait
```

This builds the React dashboard and Python backend, then starts MySQL, Mosquitto,
and the backend. Compose waits for healthy MySQL and Mosquitto before starting the
backend. The backend healthcheck verifies database access and MQTT subscriptions.

- Dashboard: http://127.0.0.1:8000/dashboard/
- Interactive API: http://127.0.0.1:8000/docs
- Health: http://127.0.0.1:8000/health

Stop any manually running backend first (Ctrl+C in its terminal), so port 8000 is
free and only one backend consumes MQTT readings. The Vite dev server is optional;
the built dashboard is available directly on port 8000. Existing host simulators
can keep using localhost:1883. A second backend connected to the same broker can
produce duplicate events and alerts, even if its HTTP port differs.

```sh
docker compose ps
docker compose logs -f backend
docker compose stop
```

`docker compose down` removes containers/networks but preserves named data volumes.
Do not add `-v` unless you intend to delete stored data. Re-run the startup command
after changing Python/frontend sources; the image contains a source snapshot and
does not use hot reload. First build requires internet access. Runtime dependencies
are pinned in `requirements.lock`; test/development dependencies are in
`requirements-dev.lock`. The Dockerfile uses a Node build stage for the frontend
and a non-root Python runtime; Node and dev dependencies are absent from runtime.
`.dockerignore` excludes local credentials, virtualenvs, node_modules and Git data.

The backend connects to `mysql:3306` and `mosquitto:1883` on the Compose network.
`API_PORT`, `MYSQL_PORT`, and `MQTT_PORT` change only published host ports. Container
credentials come from the MYSQL variables; the localhost `DATABASE_URL` is not
passed into the container. SQLAlchemy constructs its internal URL safely, including
passwords with special characters. This setup targets local development, not a
hardened public deployment. Healthchecks report readiness; they do not automatically
restart unhealthy containers. Database table creation is not a migration system.

## Run Python directly (development alternative)

Requires Python 3.10+ (macOS system Python 3.9 is too old). Do not simultaneously
run the Compose backend. Start only the dependencies:

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.lock
python -m pip install --no-deps -e .
cp -n .env.example .env
docker compose up -d --wait mysql mosquitto
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

Interactive API documentation: http://127.0.0.1:8000/docs

```sh
curl -X POST http://127.0.0.1:8000/iot/sensor-1/measurements \
  -H 'Content-Type: application/json' \
  -d '{"lat":37.98,"lon":23.73,"smoke":0.2,"gas":10,"temperature":25,"uv":3,"battery":90}'
curl http://127.0.0.1:8000/iot
curl http://127.0.0.1:8000/events
```

## Current endpoints

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Process health and storage mode |
| `POST /iot/{id}/measurements` | Validate a reading and evaluate risk |
| `GET /iot` | Latest sensor state |
| `PUT /mobiles/{id}` | Register/update location with `lat` and `lon` |
| `GET /mobiles` | Latest mobile locations |
| `GET /events` | Medium/high-risk samples in ingestion order |

HTTP handlers (`backend/main.py`), validation (`models.py`), risk rules (`risk.py`), and ingestion/state (`service.py`) are separate. MQTT ingestion reuses the same ingestion service.

Risk events are persisted in MySQL using SQLAlchemy and PyMySQL. Only medium/high-risk samples are stored, matching the original coursework. Sensor and mobile latest state is still process-local: restarting clears that state and multiple workers have independent state. Run one worker. MQTT risk notifications are implemented; authentication is not implemented yet. Optional PyTorch pattern analysis is available separately.

Configuration is read from `.env` (environment variables take precedence). `.env.example` contains local development credentials; do not use them for deployment. MySQL binds only to localhost port 3307 to avoid a local 3306 conflict. Credentials containing special characters must be URL-encoded in `DATABASE_URL`.

The initial `risk_events` table is created on application startup. Database failure prevents startup; database failures during requests return HTTP 503. Each database operation uses its own session/transaction, and failed inserts do not update the in-memory device state. Timestamps are stored as UTC with microsecond precision and returned with a UTC offset. Future schema changes require versioned migrations; automatic table creation does not update existing tables.

The Docker named volume preserves data when the container stops. Use `docker compose stop mysql` to stop it; deleting the volume deletes the stored events. If you change initialization credentials after the volume is created, MySQL will retain the original credentials.

## Coursework risk rules

| Smoke | Gas | Temperature | UV | Risk |
| --- | --- | --- | --- | --- |
| > 0.14 | > 9.15 | < 50 | < 6 | High |
| < 0.14 | > 9.15 | < 50 | < 6 | High |
| > 0.14 | > 9.15 | > 50 | > 6 | High |
| < 0.14 | < 9.15 | > 50 | > 6 | Medium |
| Other complete combinations | | | | Low |

These preserve the original behavior for complete readings, including equality falling into the final row. Units and thresholds were not scientifically established by this coursework; these rules are not suitable for real safety decisions.

Missing channels use `null` instead of the original `-100` sentinel. Incomplete readings are rejected with HTTP 422 rather than silently classified as low risk. Invalid coordinates, non-finite numbers, negative smoke/gas/UV, and battery outside 0–100 are rejected. Timestamps record server receipt time in UTC. Every non-low sample creates an event; deduplication is not implemented.

## Tests

```sh
python -m pytest -q
```

The default suite uses isolated temporary SQLite databases to test the repository and API without Docker. It does not verify MySQL compatibility. To run the opt-in integration test against a disposable MySQL test database, set `MYSQL_TEST_URL` to its `mysql+pymysql://...` URL and run `python -m pytest tests/test_mysql.py -q`. The integration test creates a uniquely identified event and leaves it in that test database.

## Next milestones

1. Improve delivery reliability (the backend is included in Compose).
2. Web dashboard.
3. Validate the optional PyTorch experiment on real sensor data.

## MQTT broker

Mosquitto runs as the `mosquitto` Compose service. Its configuration lives in
`infra/mosquitto/mosquitto.conf`. On the Mac, clients connect to `127.0.0.1:1883`
(override the host port with `MQTT_PORT`). Containers on the Compose network
connect to `mosquitto:1883`. Anonymous access is enabled for local development;
the host port is bound to loopback. Add authentication/TLS before deployment.
Persistence uses a named Docker volume; broker logs go to stdout.

To see publish/subscribe in action, open two terminals in this directory.
Start the subscriber first:

```sh
docker compose exec mosquitto mosquitto_sub -h 127.0.0.1 -t 'demo/sensor-1' -v
```

Then publish from the second terminal:

```sh
docker compose exec mosquitto mosquitto_pub -h 127.0.0.1 -t 'demo/sensor-1' -m '{"temperature":25}' -q 1
```

The first terminal should display the topic and message. Stop the subscriber
with Ctrl+C. `docker compose logs mosquitto` shows broker logs.
The Python backend subscribes to `iot/+` and `mobile/+` at startup. Set
`MQTT_ENABLED=false` to run HTTP only. `MQTT_HOST` defaults to `127.0.0.1`
and `MQTT_PORT` to `1883`. `/health` includes MQTT subscription status.
The network loop runs in a background thread, reconnects with backoff, and
re-subscribes after reconnection. Run one backend process to avoid duplicate ingestion.

## MQTT message format

Use JSON (this differs from the original Java slash-separated wire format):

- `iot/sensor-1`: `{"lat":37.98,"lon":23.73,"smoke":0.2,"gas":10,"temperature":25,"uv":3,"battery":90}`
- `mobile/user-1`: `{"lat":37.98,"lon":23.73}`

Device IDs accept letters, digits, underscores, and hyphens, up to 64 characters.
Messages are limited to 4096 bytes. Invalid messages are logged and discarded
without stopping the consumer. Database failures are logged and discarded;
there is no durable application retry queue yet. QoS 1 can deliver duplicates,
which may produce duplicate events. Offline delivery is not guaranteed because
this milestone uses a clean MQTT session. Do not retain sensor messages, as
retained readings can produce repeated events on resubscription.

With the backend running, submit a reading through the real broker:

```sh
docker compose exec mosquitto mosquitto_pub -h 127.0.0.1 -t iot/sensor-1 -q 1 \
  -m '{"lat":37.98,"lon":23.73,"smoke":0.2,"gas":10,"temperature":25,"uv":3}'
curl http://127.0.0.1:8000/iot
curl http://127.0.0.1:8000/events
```

Run the opt-in end-to-end test with both services running:

```sh
MQTT_INTEGRATION=true python -m pytest tests/test_mqtt_integration.py -q
```

It checks that invalid messages do not stop ingestion, that sensor/mobile state
reaches the API, and that the risk event survives application restart in MySQL.
It leaves one uniquely named test event in the configured database.

## Sensor simulator

Start the backend and Docker services first, then in another terminal:

```sh
source .venv/bin/activate
python -m simulators.sensor
```

It immediately publishes a low-risk sample, then medium and high, cycling every
10 seconds until Ctrl+C. Values are synthetic and chosen to exercise the existing
coursework rules; they do not represent calibrated sensors. Battery is fixed at 95.

For three samples one second apart:

```sh
python -m simulators.sensor --device-id sensor-1 --scenario cycle --count 3 --interval 1 --seed 42
```

Use `--scenario low`, `medium`, or `high` for a fixed scenario. `--lat` and `--lon`
set the sensor location. `--host` and `--port` override MQTT environment settings.
`--count 0` runs indefinitely. `python -m simulators.sensor --help` lists options.

Readings are JSON on `iot/{device-id}`, QoS 1, without retention. Console output
means the broker acknowledged the publish, not that the backend committed it.
Confirm processing through `GET /iot` and `GET /events`. A three-sample cycle
produces two risk events and leaves the latest state at high risk.
If the broker cannot connect/acknowledge within 10 seconds, the simulator exits
with an error instead of silently reporting success. It must be restarted after
that timeout. The opt-in MQTT integration suite also runs the actual simulator CLI.


## User simulator and alerts

With the backend running, start the user simulator in another terminal before
starting the sensor simulator:

```sh
source .venv/bin/activate
python -m simulators.user --user-id user-1 --lat 37.981 --lon 23.731
```

It subscribes to `mobile/user-1/alerts` and publishes its fixed location to
`mobile/user-1` immediately and every 10 seconds. `--interval` changes that period;
`--duration 30` stops after approximately 30 seconds; otherwise stop with Ctrl+C.
It re-subscribes after reconnection. A subscription/connection failure lasting
10 seconds exits with an error. It models a stationary user, not real GPS tracking.

Start a sensor in a third terminal:

```sh
source .venv/bin/activate
python -m simulators.sensor --scenario cycle --interval 3
```

For every medium/high reading, the backend first commits the event to MySQL,
then queues a JSON alert to each registered user's alert topic. This also applies
to readings submitted through HTTP when MQTT is enabled. Low-risk readings do not
send alerts. Alert topics are separate from location topics, avoiding a feedback loop.
The user terminal prints `ALERT` followed by `sensor_id`, `risk_level`,
`distance_meters`, and the reading's `received_at` timestamp.

Distance is the great-circle distance to the reporting sensor using the Haversine
formula and a 6,371,000-meter Earth radius. Unlike the original project's ad hoc
multi-sensor midpoint, it does not estimate an incident center. All registered
users are notified regardless of distance. Locations currently have no expiry or
unregister mechanism; a stopped user remains registered until backend restart.
Each non-low sample can generate another alert. Alerts are not retained, and
there is no offline replay, deduplication, or durable retry/outbox yet. A publish
failure is logged and does not undo the committed event. Queuing a notification
does not prove a user received it.

The opt-in integration suite runs both actual simulator CLIs and verifies that a
user receives a high-risk alert with the correct sensor ID and distance.


## React / TypeScript dashboard

The frontend lives in `frontend/`: React, strict TypeScript, Vite, and Zod runtime
validation of API responses. No mock readings are embedded. It polls `/health`,
`/iot`, `/mobiles`, and `/events` every 3 seconds, without overlapping refreshes.
Failed requests preserve the last successful snapshot with an error banner.
Requests time out after 8 seconds; polling retries automatically. Pause, manual
refresh, sensor search, risk filtering, and client-side event pagination are available.
The current API returns all events, so pagination does not yet reduce database
or network load. Dashboard totals and readings come from separate requests and
are not an atomic snapshot. User locations and sensor state remain process-local.

Development (Node.js 20.19+ or 22.12+), with FastAPI running on port 8000:

```sh
cd frontend
npm ci
npm run dev
```

Open http://127.0.0.1:5173/dashboard/ . Vite proxies API requests to FastAPI,
avoiding cross-origin configuration. Keep the frontend server running while using
this URL. For a build served directly by FastAPI:

```sh
cd frontend
npm run build
```

Restart FastAPI after the first build, then visit
http://127.0.0.1:8000/dashboard/ . The static mount is enabled at application creation
only when `frontend/dist` exists. API URLs stay unchanged. `npm run build` runs
strict type checking before bundling; `npm run typecheck` runs only type checking.
Built files and `node_modules` are ignored; `package-lock.json` is tracked for
reproducible installs. Rebuild after frontend source changes for FastAPI hosting.


## Optional PyTorch anomaly detection

A window-based autoencoder can analyze 16 consecutive sensor readings and expose
an anomaly score separately from the rule-based risk level. It is trained and
evaluated on synthetic time series, with independent train/validation/test
sequences and a statistical baseline. No real-world detection accuracy is claimed.
The base Docker setup keeps this feature disabled. See [the ML experiment guide](ml/README.md)
for training, results, limitations, the time-series simulator, and the optional
ML-enabled Docker Compose command. Scores are visible at `GET /anomalies` and in
the dashboard when a trained model is explicitly enabled.
