# skrFieldWatch

**skrFieldWatch** is an IoT environmental monitoring platform that turns simulated sensor measurements into risk events, user alerts, and a live dashboard. Sensors publish temperature, smoke, gas, and UV readings over MQTT. A Python/FastAPI backend applies risk rules, stores medium/high-risk events in MySQL, and sends location-aware MQTT alerts. A React/TypeScript frontend displays readings, registered users, and event history. An optional PyTorch autoencoder analyzes sequences of readings for unusual patterns, independently of the risk rules.

The project reimplements and extends a university team project originally built with Java/Spring Boot and Android simulators. It uses synthetic data and coursework thresholds; it is a development and learning project, not a validated environmental safety system.

## Features

- MQTT ingestion with validation, reconnect backoff, and automatic re-subscription.
- Rule-based risk evaluation and persistent MySQL event history.
- MQTT alerts containing the reporting sensor, risk level, and user-to-sensor distance.
- React dashboard with automatic refresh, search, risk filters, and event pagination.
- Optional PyTorch anomaly detection over 16 consecutive readings per sensor.
- Clickable **Unusual pattern** details: score, threshold, per-channel reconstruction error, and the exact analyzed readings.
- Python simulators for sensors, users, and continuous time-series scenarios.
- Docker Compose startup for backend, MySQL, and Mosquitto, including the built frontend.

## Screenshots

Dashboard with sensor readings, anomaly status, and persisted event history:

![skrFieldWatch dashboard with sensor readings and risk event history](docs/screenshots/dashboard.jpg)

Anomaly details with reconstruction score, threshold, and channel error breakdown:

![Unusual pattern detail dialog showing the score and per-channel reconstruction errors](docs/screenshots/anomaly-details.jpg)

Screenshots show simulated data from the local development environment.

## Architecture

```mermaid
flowchart LR
    S[Sensor simulators] -->|MQTT readings| B[Mosquitto broker]
    U[User simulator] -->|MQTT location| B
    B -->|Subscribed topics| API[Python / FastAPI backend]
    API --> R[Risk rules]
    R -->|Medium/high events| DB[(MySQL)]
    R -->|Risk alerts| B
    B -->|User alert topic| U
    API --> AE[Optional PyTorch autoencoder]
    AE --> A[In-memory anomaly results]
    W[React / TypeScript dashboard] -->|HTTP GET| API
    API -->|JSON: state, history, anomaly details| W
```

MQTT carries device messages and alerts. HTTP endpoints provide data to the dashboard and an alternative way to submit readings. Both ingestion paths use the same application service.

The Docker `backend` container runs FastAPI and serves the **compiled frontend files** at `/dashboard/`. React runs in the browser. Node.js/Vite are used during the image build, not as a frontend server in the runtime container.

## Quick start: Docker Compose

Requires Docker Desktop with Compose. Run from the repository root:

```sh
git clone https://github.com/sdi1800180/iot-monitoring-platform.git
cd iot-monitoring-platform
cp -n .env.example .env
docker compose up --build -d --wait
```

| View | URL |
| --- | --- |
| Dashboard | [localhost:8000/dashboard/](http://127.0.0.1:8000/dashboard/) |
| Interactive API docs | [localhost:8000/docs](http://127.0.0.1:8000/docs) |
| Service health | [localhost:8000/health](http://127.0.0.1:8000/health) |

Compose waits for healthy MySQL and Mosquitto before starting the backend. The backend healthcheck verifies database access and MQTT subscriptions. The first build needs internet access. This base setup has ML **disabled**; see the ML instructions below to enable it.

Stop any manually running `uvicorn` first. Use one backend consumer per broker: running a second backend can create duplicate events and alerts, even on a different HTTP port. The Vite dev server is unnecessary when using the built Docker dashboard.

```sh
docker compose ps
docker compose logs -f backend
docker compose stop
```

`-d` runs services in the background. `--wait` waits for readiness and then returns the terminal prompt. `Ctrl+C` while following logs stops log viewing, not the containers. Re-run the startup command after source changes to rebuild the image. `docker compose down` removes containers/networks but preserves named volumes; adding `-v` deletes stored volume data.

## Run the sensor and user demo

Host-side simulators require Python 3.10+ and a virtual environment. Some macOS installations provide Python 3.9 by default; select a newer interpreter if necessary.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.lock
python -m pip install --no-deps -e .
```

Keep the Docker services running. In one terminal, register a user and listen for alerts:

```sh
source .venv/bin/activate
python -m simulators.user --user-id user-1 --lat 37.981 --lon 23.731
```

In another terminal, send sensor measurements:

```sh
source .venv/bin/activate
python -m simulators.sensor --device-id sensor-1 --scenario cycle --interval 3
```

The sensor cycles through **low → medium → high** risk scenarios. The user prints `LOCATION` updates and receives `ALERT` messages for medium/high readings. The dashboard shows the latest readings and persisted events.

- Sensor: `--scenario low|medium|high|cycle`, `--count 3` for a finite run, `--seed 42` for reproducible values; count defaults to unlimited.
- User: fixed location, published every 10 seconds by default; `--duration 30` stops after approximately 30 seconds.
- Both simulators support `--host`, `--port`, and `--interval`. Stop them with **Ctrl+C**.
- Broker acknowledgement confirms message delivery to the broker, not successful backend processing. Verify processing through the dashboard or API.

Alerts go to **all registered users**, regardless of distance. Distance uses the Haversine formula to the reporting sensor, not an estimated incident center. Locations do not expire, so a stopped user remains registered until backend restart. Low-risk samples do not generate alerts.

## PyTorch anomaly detection

This feature uses a small **autoencoder trained from scratch** with the open-source PyTorch library. It does not use a pretrained model, LLM, RAG, or OCR.

| Aspect | Implementation |
| --- | --- |
| Input | 16 ordered readings × 4 channels = 64 values |
| Network | 64 → 32 → 8 → 32 → 64, ReLU hidden layers |
| Training | Normal synthetic sequences; Adam optimizer and reconstruction MSE |
| Scaling | Per-feature mean/std fitted only on training data |
| Score | Mean squared reconstruction error of the standardized window |
| Threshold | 99th percentile of scores on separate normal validation data |
| Evaluation | Separate generated normal, spike, drift, and stuck-sensor sequences; statistical baseline |

**Risk and anomaly are different outputs.** `riskLevel` comes from explicit coursework rules. The model's score indicates departure from its learned synthetic normal patterns. An unusual pattern does not itself create a risk event or MQTT alert, and may appear alongside `LOW_RISK`.

### Train and enable the model

With the host virtual environment active:

```sh
python -m pip install -r requirements-ml.lock
python -m ml.train
docker compose -f docker-compose.yml -f docker-compose.ml.yml up --build -d --wait
```

Training produces `ml/artifacts/autoencoder.pt` and `ml/artifacts/evaluation.json`. The weights are ignored by Git and must be generated after cloning. The ML Compose override installs optional dependencies and mounts the artifact directory read-only. Use both Compose files for subsequent ML rebuilds. An explicitly configured missing/incompatible checkpoint prevents startup.

To return to the base setup:

```sh
docker compose -f docker-compose.yml up --build -d --wait
```

### Try a spike

With the ML-enabled stack running, open the dashboard and run:

```sh
python -m simulators.timeseries --device-id spike-demo --scenario spike --count 64 --interval 1
```

The first 16 readings fill the model window. A brief spike is injected at sample 33; a subsequent refresh should show **Unusual pattern**. The indication can persist while the spike remains inside the rolling window. Use `--scenario normal`, `drift`, or `stuck` with different device IDs to compare behaviors.

Click **Unusual pattern** to inspect a fixed snapshot containing the sensor ID, time, score, threshold, ratio to threshold, per-channel reconstruction error, and all 16 analyzed readings. Channel error shares describe the model error; they are not causal explanations. Close with the Close button, Escape, or the backdrop.

The existing low/medium/high simulator intentionally jumps between operating regimes and may look anomalous to this narrowly trained model. Use the time-series simulator to demonstrate learned normal behavior.

See the [ML experiment guide](ml/README.md) and [recorded evaluation](ml/artifacts/evaluation.json) for exact splits, metrics, baseline, and limitations. Strong results on this simple synthetic generator **do not establish real-world accuracy**. Real sensor validation, different operating regimes, resampling, and drift monitoring remain future work.

## HTTP API and MQTT topics

| Endpoint | Purpose |
| --- | --- |
| `GET /health` | Database connectivity and MQTT subscription status |
| `GET /iot` | Latest sensor state and rule-based risk |
| `GET /mobiles` | Registered user locations |
| `GET /events` | Persisted medium/high-risk events, in ingestion order |
| `GET /anomalies` | ML enabled status and latest per-sensor results/details |
| `POST /iot/{id}/measurements` | Alternative HTTP measurement ingestion |
| `PUT /mobiles/{id}` | Alternative HTTP user-location update |

The dashboard polls the five GET endpoints every 3 seconds. It validates responses with Zod, preserves the last successful snapshot on errors, and supports pausing and manual refresh. HTTP ingestion and MQTT ingestion call the same service.

| MQTT topic | Direction | Example payload |
| --- | --- | --- |
| `iot/sensor-1` | Sensor → backend | `{"lat":37.98,"lon":23.73,"smoke":0.2,"gas":10,"temperature":25,"uv":3,"battery":95}` |
| `mobile/user-1` | User → backend | `{"lat":37.981,"lon":23.731}` |
| `mobile/user-1/alerts` | Backend → user | `sensor_id`, `risk_level`, `distance_meters`, `received_at` |

The backend subscribes to `iot/+` and `mobile/+`; alert topics are separate to prevent feedback loops. IDs use 1–64 letters, digits, underscores, or hyphens. JSON payloads are limited to 4,096 bytes. Invalid messages are logged/discarded. Publishers use QoS 1 without retention; duplicate delivery is possible.

## Repository structure

```text
backend/                 FastAPI, validation, risk rules, MQTT, persistence, alerts
frontend/                React, TypeScript, Vite, Zod, anomaly details dialog
simulators/              Sensor, user, and time-series MQTT clients
ml/
  data.py                Synthetic sequence generation
  model.py               Autoencoder architecture
  train.py               Training, calibration, evaluation, checkpoint export
  detector.py            Rolling per-sensor inference and detail snapshots
  artifacts/             Trained weights (ignored) and recorded evaluation
infra/mosquitto/          Broker configuration
tests/                   API, simulator, persistence, MQTT, and ML tests
Dockerfile               Frontend build stage and non-root Python runtime
docker-compose.yml       Base backend/MySQL/Mosquitto stack
docker-compose.ml.yml    Optional ML override
```

## Local development

For Python development, use the virtualenv setup above. Stop the Compose backend first, then run only its dependencies and one local backend:

```sh
docker compose stop backend
docker compose up -d --wait mysql mosquitto
python -m uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

For ML-enabled local Python, install/train as above and prefix the last command with `ANOMALY_MODEL_PATH=ml/artifacts/autoencoder.pt`.

Frontend development requires Node.js 20.19+ or 22.12+:

```sh
cd frontend
npm ci
npm run dev
```

Open [localhost:5173/dashboard/](http://127.0.0.1:5173/dashboard/). Vite proxies API requests to port 8000. `npm run build` performs strict TypeScript checking and builds static files; `npm run typecheck` checks types only. Restart local FastAPI after the first build to activate its `/dashboard` mount. Rebuild the Docker image to update the container's frontend.

## Tests

With development dependencies installed:

```sh
python -m pytest -q
npm run build --prefix frontend
```

Default persistence/API tests use isolated temporary SQLite databases. ML tests run when optional Torch/NumPy dependencies are installed and otherwise skip. Real service tests are opt-in:

```sh
# Requires local MySQL/Mosquitto and the configured .env.
MQTT_INTEGRATION=true python -m pytest tests/test_mqtt_integration.py -q

# Point this at a disposable test database, using its own credentials.
MYSQL_TEST_URL='mysql+pymysql://USER:PASSWORD@HOST:PORT/TEST_DATABASE' \
  python -m pytest tests/test_mysql.py -q
```

The MQTT integration tests create their own backend consumers; stop the normal Compose backend first while keeping MySQL/Mosquitto running. Tests leave uniquely named events in the configured database. ML tests check warmup, device isolation, gap reset, trained inference, separation from risk rules, and consistency of detail snapshots.

## Configuration and current limits

- Copy `.env.example` to `.env`; `.env` is ignored. Example credentials are for local development. Environment variables take precedence for Python configuration.
- Host defaults: API `8000`, MySQL `3307`, MQTT `1883`, all published on loopback. `API_PORT`, `MYSQL_PORT`, and `MQTT_PORT` change published ports. Container connections use `mysql:3306` and `mosquitto:1883`; the host's `DATABASE_URL` is not passed into the backend container.
- Use URL-encoded credentials in a manually supplied `DATABASE_URL`. Compose builds the internal SQLAlchemy URL from MYSQL variables. Existing MySQL volumes retain their original initialization credentials.
- MySQL persists only medium/high-risk samples, not all readings. Latest device states, user locations, ML buffers, and anomaly details live in memory and reset on backend restart. Keep one backend worker.
- ML assumes a consistent sampling interval per stream. It scores ordered values, not timestamp intervals. A gap longer than 30 seconds resets the 16-sample window.
- MQTT sessions are clean; offline replay is not guaranteed. Database/message failures and failed alert publication have no durable retry/outbox. Events/alerts are not deduplicated.
- Event pagination is client-side: `/events` returns all history. Dashboard requests do not form an atomic snapshot. Server-side pagination and bounded retention are future improvements.
- Mosquitto permits anonymous local access. API authentication, broker authentication/TLS, versioned database migrations, expired-location handling, and distance-based alert filtering are not implemented.
- Risk thresholds and their strict equality behavior are preserved from the coursework in [`backend/risk.py`](backend/risk.py). They have no established scientific validity or physical-unit specification. Incomplete readings are rejected instead of classified as low risk.
