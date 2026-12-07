"""Independent synthetic sequences; splits use disjoint random seeds, not shuffled windows."""
import numpy as np

FEATURES = ('temperature', 'smoke', 'gas', 'uv')
WINDOW = 16


def sequence(seed: int, length: int = WINDOW, anomaly: str = 'normal') -> np.ndarray:
    rng = np.random.default_rng(seed)
    t = np.arange(length)
    phase = rng.uniform(0, 2 * np.pi)
    period = rng.uniform(28, 38)
    wave = np.sin(2 * np.pi * t / period + phase)
    second = np.cos(2 * np.pi * t / period + phase)
    values = np.stack([
        26 + rng.normal(0, .35) + 2.5 * wave,
        .06 + rng.normal(0, .002) + .012 * wave,
        3 + rng.normal(0, .1) + .7 * wave,
        3 + rng.normal(0, .1) + .8 * second,
    ], axis=1)
    values += rng.normal(size=values.shape) * np.array([.08, .0005, .025, .025])
    start = length // 2
    if anomaly == 'spike':
        values[start, :] += [12, .12, 7, 4]
    elif anomaly == 'drift':
        values[start:, :] += np.linspace(0, 1, length-start)[:, None] * [10, .08, 5, 3]
    elif anomaly == 'stuck':
        values[start:] = values[start-1]
    elif anomaly != 'normal':
        raise ValueError(f'Unknown anomaly: {anomaly}')
    return np.maximum(values, 0).astype(np.float32)


def windows(seed: int, count: int, anomaly: str = 'normal') -> np.ndarray:
    rng = np.random.default_rng(seed)
    return np.stack([sequence(int(value), anomaly=anomaly)
                     for value in rng.integers(0, 2**53, size=count)])
