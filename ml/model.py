import torch
from torch import nn
from ml.data import WINDOW, FEATURES


class Autoencoder(nn.Module):
    def __init__(self):
        super().__init__()
        size = WINDOW * len(FEATURES)
        self.network = nn.Sequential(nn.Linear(size, 32), nn.ReLU(), nn.Linear(32, 8),
                                     nn.ReLU(), nn.Linear(8, 32), nn.ReLU(), nn.Linear(32, size))

    def forward(self, inputs):
        return self.network(inputs)


@torch.inference_mode()
def scores(model, inputs):
    model.eval()
    return ((model(inputs) - inputs) ** 2).mean(dim=1)
