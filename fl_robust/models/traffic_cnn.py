import torch
import torch.nn as nn


class TrafficCNN(nn.Module):
    """Same layout as SmallCNN (features.0/3/6, head.1/3) plus fixed input standardisation. No BatchNorm, so the
    whole model state is `parameters()` and a client update is one flat vector."""

    def __init__(self, mean, std, num_classes=43):
        super().__init__()
        self.register_buffer("mean", mean.view(1, 3, 1, 1).clone())
        self.register_buffer("std", std.view(1, 3, 1, 1).clone())
        self.features = nn.Sequential(
            nn.Conv2d(3, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
            nn.Conv2d(64, 128, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        )
        self.head = nn.Sequential(nn.Flatten(), nn.Linear(128 * 4 * 4, 256), nn.ReLU(), nn.Linear(256, num_classes))

    def forward(self, x):
        return self.head(self.features((x - self.mean) / self.std))
