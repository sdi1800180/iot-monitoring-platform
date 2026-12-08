from datetime import datetime, timedelta, timezone

import pytest
pytest.importorskip('torch')
pytest.importorskip('numpy')
import torch

from backend.models import DeviceState
from ml.data import FEATURES, WINDOW, sequence, windows
from ml.detector import Detector
from ml.model import Autoencoder


@pytest.fixture
def checkpoint(tmp_path):
    path = tmp_path/'model.pt'
    torch.manual_seed(1)
    torch.save({'state_dict':Autoencoder().state_dict(), 'mean':torch.zeros(4),
                'std':torch.ones(4), 'threshold':1.,'window_size':WINDOW,
                'features':list(FEATURES),'version':'test'},path)
    return path


def state(device, row, timestamp):
    return DeviceState(id=device,lat=37,lon=23,riskLevel='LOW_RISK',received_at=timestamp,
                       **{name:float(value) for name,value in zip(FEATURES,row)})


def test_warmup_device_isolation_and_gap_reset(checkpoint):
    detector = Detector(checkpoint)
    timestamp = datetime.now(timezone.utc)
    rows = sequence(42)
    for index,row in enumerate(rows):
        result = detector.observe(state('s1',row,timestamp+timedelta(seconds=index)))
        assert result['status'] == ('ready' if index == WINDOW-1 else 'warming_up')
    assert result['score'] >= 0
    assert detector.observe(state('s2',rows[0],timestamp))['samples'] == 1
    reset = detector.observe(state('s1',rows[0],timestamp+timedelta(seconds=100)))
    assert reset['status']=='warming_up' and reset['score'] is None


def test_generator_reproducibility_and_independent_splits():
    import numpy as np
    assert np.array_equal(windows(101,2),windows(101,2))
    assert not np.array_equal(windows(101,2),windows(202,2))
    for kind in ['normal','spike','drift','stuck']:
        assert np.isfinite(sequence(42,anomaly=kind)).all()
        assert (sequence(42,anomaly=kind)>=0).all()


def test_api_exposes_separate_anomaly_state_without_changing_risk(checkpoint,tmp_path):
    from fastapi.testclient import TestClient
    from backend.main import create_app
    with TestClient(create_app(f'sqlite:///{tmp_path / "api.db"}',mqtt_enabled=False,
                               anomaly_model_path=str(checkpoint))) as client:
        for row in sequence(42):
            payload={'lat':37,'lon':23,**{name:float(value) for name,value in zip(FEATURES,row)}}
            assert client.post('/iot/s1/measurements',json=payload).status_code==201
        result=client.get('/anomalies').json()
        assert result['enabled'] is True
        assert result['devices']['s1']['status']=='ready'
        assert client.get('/iot').json()['s1']['riskLevel']=='LOW_RISK'
        assert client.get('/events').json()==[]


def test_trained_checkpoint_distinguishes_held_out_spike(tmp_path):
    from ml.train import train
    train(tmp_path, epochs=100)
    detector = Detector(tmp_path/'autoencoder.pt')
    timestamp = datetime.now(timezone.utc)
    results = {}
    for kind in ['normal','spike']:
        for index,row in enumerate(sequence(808,anomaly=kind)):
            results[kind] = detector.observe(state(kind,row,timestamp+timedelta(seconds=index)))
    assert results['normal']['is_anomaly'] is False
    assert results['spike']['is_anomaly'] is True
    assert results['spike']['score'] > results['normal']['score']


def test_details_preserve_exact_scored_window(checkpoint):
    detector = Detector(checkpoint)
    timestamp = datetime.now(timezone.utc)
    rows = sequence(42,anomaly='spike')
    for index,row in enumerate(rows):
        result = detector.observe(state('s1',row,timestamp+timedelta(seconds=index)))
    assert len(result['window']) == WINDOW
    assert result['window'][8]['temperature'] == pytest.approx(float(rows[8,0]))
    assert result['window'][0]['received_at'] == timestamp.isoformat()
    assert sum(result['feature_errors'].values())/len(FEATURES) == pytest.approx(result['score'])
    frozen_window = [dict(row) for row in result['window']]
    detector.observe(state('s1',rows[-1],timestamp+timedelta(seconds=WINDOW)))
    assert result['window'] == frozen_window
    assert detector.results['s1']['window'][0]['received_at'] != frozen_window[0]['received_at']
