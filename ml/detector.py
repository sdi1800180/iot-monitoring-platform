"""Per-device rolling inference; risk classification remains separate."""
from collections import deque
from datetime import datetime
import math
from pathlib import Path

import torch
from ml.data import FEATURES, WINDOW
from ml.model import Autoencoder, scores


class Detector:
    def __init__(self, path: str | Path, max_gap_seconds: float = 30):
        checkpoint = torch.load(path, map_location='cpu', weights_only=True)
        if checkpoint['features'] != list(FEATURES) or checkpoint['window_size'] != WINDOW:
            raise ValueError('Incompatible model features or window size')
        self.model = Autoencoder()
        self.model.load_state_dict(checkpoint['state_dict'])
        self.model.eval()
        self.mean, self.std = checkpoint['mean'], checkpoint['std']
        self.threshold = float(checkpoint['threshold'])
        if not math.isfinite(self.threshold) or self.threshold <= 0 or not torch.isfinite(self.mean).all() or not torch.isfinite(self.std).all() or (self.std <= 0).any():
            raise ValueError('Invalid model normalization or threshold')
        self.version = checkpoint['version']
        self.buffers = {}
        self.times = {}
        self.results = {}
        self.max_gap_seconds = max_gap_seconds

    def observe(self, state):
        now = state.received_at
        previous = self.times.get(state.id)
        if previous is not None and (now-previous).total_seconds() > self.max_gap_seconds:
            self.buffers.pop(state.id, None)
        buffer = self.buffers.setdefault(state.id, deque(maxlen=WINDOW))
        buffer.append([getattr(state, name) for name in FEATURES])
        self.times[state.id] = now
        result = {'status':'warming_up', 'samples':len(buffer), 'window_size':WINDOW,
                  'score':None, 'threshold':self.threshold, 'is_anomaly':None,
                  'model_version':self.version, 'received_at':now.isoformat()}
        if len(buffer) == WINDOW:
            values = torch.tensor(list(buffer), dtype=torch.float32)
            inputs = ((values-self.mean)/self.std).reshape(1,-1)
            score = float(scores(self.model, inputs).item())
            result.update(status='ready', score=score, is_anomaly=score > self.threshold)
        self.results[state.id] = result
        return result
