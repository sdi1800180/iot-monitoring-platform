# Synthetic time-series anomaly detection

This experiment adds a PyTorch autoencoder alongside the existing risk rules.
Its output means "this sequence differs from the learned synthetic normal pattern",
not "this environment is dangerous". It does not change `riskLevel`, create risk
records, or send risk alerts. It is an initial reproducible experiment, not a
production ML system.

## Run the experiment

From the repository root with the Python virtualenv active:

```sh
python -m pip install -r requirements-ml.lock
python -m ml.train
```

This produces `ml/artifacts/autoencoder.pt` (ignored by Git) and
`ml/artifacts/evaluation.json` (tracked as an experiment report). Training runs on
CPU with a fixed seed and one thread. Numerical results can vary across PyTorch
versions and hardware. Only load checkpoints you generated or trust. The loader
uses `weights_only=True` and CPU loading; the file contains a state dictionary,
feature normalization, threshold, feature order, and model version.

## Data and method

- Four channels: temperature, smoke, gas, UV, in that exact feature order.
- Window size: 16 ordered samples. Intervals are not model inputs; this experiment
  assumes a consistent sampling interval per stream. The synthetic time scale is
  arbitrary. Real deployments need timestamps, resampling, and missing-data handling.
- Generator: smooth correlated oscillations with small noise and independent
  sequence offsets, phases, and periods. Spikes, drift, and frozen values are
  injected into separate test sequences. No physical units are established.
- Split by independent generated sequences and distinct random seeds, not shuffled
  overlapping windows. Train: 1,600 normal sequences. Validation: 400 normal.
  Test: 400 normal plus 200 for each anomaly type. The test anomaly begins halfway
  through a 16-sample window, so this is not a detection-latency evaluation.
- Fit mean/std only on training data, per feature. Flatten standardized windows
  from 16×4 into 64 inputs.
- Autoencoder: 64 → 32 → 8 → 32 → 64, ReLU hidden layers. Adam, learning rate
  0.001, batches of 128, 100 epochs. The epoch count is fixed, not selected on test.
- Score: mean squared reconstruction error over the 64 standardized inputs.
- Threshold: 99th percentile of normal validation scores. Values strictly above
  it are anomalous. The test set is not used to fit scaling or choose the threshold.
- Baseline: maximum absolute feature z-score per window, calibrated at the same
  validation percentile. It can catch extreme values but is less suited to frozen
  values whose magnitudes are otherwise normal.

## Recorded evaluation

See [evaluation.json](artifacts/evaluation.json) for exact counts, split seeds,
threshold, dependency version, and checkpoint hash. The default 100-epoch run gave:

| Metric | Autoencoder | Feature z-score baseline |
| --- | --- | --- |
| False-positive rate on 400 normal windows | 0.25% | 0.50% |
| Recall on 200 spike windows | 100% | 100% |
| Recall on 200 drift windows | 100% | 100% |
| Recall on 200 frozen-sensor windows | 100% | 0.50% |

These very high scores reflect deliberately simple injected anomalies and shared
generator assumptions. They are **not evidence of real-world generalization**.
A frozen real sensor may be indistinguishable from a stable environment. Different
noise, offsets, correlations, sensor types, or normal operating regimes can cause
false positives or missed anomalies. The benchmark has no real sensor dataset,
cross-device validation, class-prevalence estimate, model drift monitoring, or
out-of-distribution performance measurement.

## Enable in the application

### Docker Compose

Train the checkpoint on the host first, then:

```sh
docker compose -f docker-compose.yml -f docker-compose.ml.yml up --build -d --wait
```

The override installs optional ML dependencies and mounts the local artifact
directory read-only. The ordinary Compose setup stays lightweight and ML-disabled.
Use the same two `-f` options when rebuilding the ML setup. To return to the base
setup, run `docker compose -f docker-compose.yml up --build -d --wait`.
A missing or incompatible explicitly configured model prevents startup rather
than silently pretending ML is active.

### Local Python

Stop the Compose backend to avoid a second consumer, keep MySQL/Mosquitto running,
then start:

```sh
ANOMALY_MODEL_PATH=ml/artifacts/autoencoder.pt python -m uvicorn backend.main:app --reload
```

`GET /anomalies` returns whether the model is enabled and each sensor's latest
result. Sensors warm up for 16 complete samples before a score is available.
Each sensor has a separate rolling buffer. A gap longer than 30 seconds resets
its buffer. Buffers/results live in memory and reset on backend restart; no ML
scores are persisted. Inference failures are logged without changing risk-rule
processing. The dashboard shows score, threshold, and a separate pattern label.
The existing random low/medium/high simulator does not match the learned normal
process and may correctly appear anomalous under this narrow synthetic model.

## Stream synthetic sequences

With the ML-enabled backend running:

```sh
python -m simulators.timeseries --device-id normal-demo --scenario normal --count 64 --interval 1
python -m simulators.timeseries --device-id spike-demo --scenario spike --count 64 --interval 1
python -m simulators.timeseries --device-id drift-demo --scenario drift --count 64 --interval 1
python -m simulators.timeseries --device-id stuck-demo --scenario stuck --count 64 --interval 1
```

This simulator needs NumPy. It publishes the same validated MQTT schema as the
original simulator; anomaly injection begins halfway through the stream. Separate
IDs avoid mixing scenarios into one buffer. Scores can remain elevated while the
anomaly remains inside a rolling window. Frozen values that persist long after
the transition may stop being detected; this model is not a dedicated liveness check.

## Tests

```sh
python -m pytest -q
```

ML tests skip when optional dependencies are absent. They check generator
reproducibility, per-device warmup, gap reset, inference/API separation from risk,
and exported model inference on independent generated windows.


### Inspect an unusual pattern

Click **Unusual pattern** on a sensor card to open its details. The dialog keeps
an immutable snapshot of the selected result while polling continues: sensor ID,
receipt time, reconstruction score, threshold, ratio to threshold, per-channel
standardized reconstruction error, and the 16 raw readings used for that score.
Channel error shares are descriptive, not causal explanations. Close with the
Close button, Escape, or the backdrop. Detail snapshots remain memory-only.
