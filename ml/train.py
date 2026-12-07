"""Train on normal windows, calibrate on normal validation data, evaluate once on held-out data."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch

from ml.data import FEATURES, WINDOW, windows
from ml.model import Autoencoder, scores


def train(output: Path, epochs: int = 100):
    torch.set_num_threads(1)
    torch.manual_seed(42)
    torch.use_deterministic_algorithms(True)
    train_raw = windows(101, 1600)
    validation = windows(202, 400)
    # Fit scaling exclusively on training data, per feature, before flattening windows.
    mean = train_raw.mean(axis=(0, 1))
    std = train_raw.std(axis=(0, 1)).clip(min=1e-6)
    def encode(raw):
        return torch.from_numpy(((raw-mean)/std).reshape(len(raw), -1))
    inputs = encode(train_raw)
    model = Autoencoder()
    optimizer = torch.optim.Adam(model.parameters(), lr=.001)
    for _ in range(epochs):
        model.train()
        for indices in torch.randperm(len(inputs)).split(128):
            batch = inputs[indices]
            optimizer.zero_grad()
            loss = torch.nn.functional.mse_loss(model(batch), batch)
            loss.backward()
            optimizer.step()
    threshold = float(torch.quantile(scores(model, encode(validation)), .99))
    # Neither these windows nor their labels choose the threshold or model parameters.
    normal_scores = scores(model, encode(windows(303, 400))).numpy()
    anomaly_scores = {kind: scores(model, encode(windows(seed, 200, kind))).numpy()
                      for kind, seed in [('spike',404), ('drift',505), ('stuck',606)]}
    tp = sum(int((values > threshold).sum()) for values in anomaly_scores.values())
    fp = int((normal_scores > threshold).sum())
    fn, tn = 600-tp, 400-fp
    precision, recall = tp/max(tp+fp,1), tp/600
    # Transparent non-neural comparator, calibrated on the same normal validation set.
    def baseline(raw):
        return np.abs((raw-mean)/std).max(axis=(1,2))
    baseline_threshold = float(np.quantile(baseline(validation), .99))
    baseline_fp = int((baseline(windows(303,400)) > baseline_threshold).sum())
    baseline_recall = {kind:float((baseline(windows(seed,200,kind)) > baseline_threshold).mean())
                       for kind,seed in [('spike',404),('drift',505),('stuck',606)]}
    report = {
        'experiment': 'synthetic-autoencoder-v1', 'torch_version': str(torch.__version__),
        'seed': 42, 'window_size': WINDOW, 'features': list(FEATURES), 'epochs': epochs,
        'split_seeds': {'train':101,'validation':202,'test_normal':303,'test_spike':404,'test_drift':505,'test_stuck':606},
        'counts': {'train_normal':1600,'validation_normal':400,'test_normal':400,'test_each_anomaly':200},
        'threshold_method': '99th percentile of normal validation MSE', 'threshold': threshold,
        'confusion_matrix': {'tp':tp,'fp':fp,'tn':tn,'fn':fn},
        'precision': precision, 'recall': recall, 'f1': 2*precision*recall/max(precision+recall,1e-12),
        'false_positive_rate':fp/400,
        'baseline': {'method':'maximum absolute feature z-score per window',
                     'threshold':baseline_threshold,'false_positive_rate':baseline_fp/400,
                     'recall_by_anomaly':baseline_recall},
        'recall_by_anomaly':{kind:float((values>threshold).mean()) for kind,values in anomaly_scores.items()},
        'limitations': ['Synthetic data only; no real-world accuracy claim.',
                         'Train and test share the same generator family; this is an in-distribution benchmark.',
                         'Window-level metrics, not incident-level or streaming detection latency.',
                         'Stuck sensors may be missed when frozen values resemble normal behavior.',
                         'No risk classification or safety decisions are delegated to the model.'],
    }
    output.mkdir(parents=True, exist_ok=True)
    path = output/'autoencoder.pt'
    torch.save({'state_dict':model.state_dict(), 'mean':torch.tensor(mean), 'std':torch.tensor(std),
                'threshold':threshold, 'window_size':WINDOW, 'features':list(FEATURES),
                'version':'synthetic-autoencoder-v1'}, path)
    report['checkpoint_sha256'] = hashlib.sha256(path.read_bytes()).hexdigest()
    (output/'evaluation.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report, indent=2))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('ml/artifacts'))
    parser.add_argument('--epochs', type=int, default=100)
    args = parser.parse_args()
    if args.epochs < 1:
        parser.error('epochs must be positive')
    train(args.output, args.epochs)
