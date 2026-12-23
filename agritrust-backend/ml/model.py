import torch
import torch.nn as nn


class TomatoClassifierCNN(nn.Module):
    """
    Lightweight, reusable CNN for tomato grading and freshness classification.
    Designed to be trained from scratch on 128x128 images without external pretrained weights.
    """
    def __init__(self, num_classes: int = 10, dropout_rate: float = 0.3):
        super().__init__()
        self.features = nn.Sequential(
            # Block 1: 128x128 -> 64x64
            nn.Conv2d(3, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),

            # Block 2: 64x64 -> 32x32
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),

            # Block 3: 32x32 -> 16x16
            nn.Conv2d(64, 128, kernel_size=3, padding=1),
            nn.BatchNorm2d(128),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),

            # Block 4: 16x16 -> 8x8
            nn.Conv2d(128, 256, kernel_size=3, padding=1),
            nn.BatchNorm2d(256),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(kernel_size=2, stride=2),
        )

        self.pool = nn.AdaptiveAvgPool2d((4, 4))
        self.classifier = nn.Sequential(
            nn.Flatten(),
            nn.Dropout(p=dropout_rate),
            nn.Linear(256 * 4 * 4, 256),
            nn.ReLU(inplace=True),
            nn.Dropout(p=dropout_rate),
            nn.Linear(256, num_classes),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.features(x)
        x = self.pool(x)
        x = self.classifier(x)
        return x


def get_model(num_classes: int = 10, device: str = "cpu") -> TomatoClassifierCNN:
    model = TomatoClassifierCNN(num_classes=num_classes)
    return model.to(device)


class TomatoTransferClassifier(nn.Module):
    """
    Transfer-learning classifier using pretrained MobileNetV3-Small backbone (224x224).
    """
    def __init__(self, num_classes: int = 10, pretrained: bool = True, dropout_rate: float = 0.2):
        super().__init__()
        from torchvision.models import mobilenet_v3_small, MobileNet_V3_Small_Weights

        weights = MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
        backbone = mobilenet_v3_small(weights=weights)
        in_features = backbone.classifier[3].in_features
        backbone.classifier[2] = nn.Dropout(p=dropout_rate)
        backbone.classifier[3] = nn.Linear(in_features, num_classes)
        self.backbone = backbone

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.backbone(x)


class TomatoQualityClassifier(nn.Module):
    """
    Unified 3-class (Fresh, Moderate, Spoiled) transfer-learning classifier
    supporting mobilenet_v3_small, efficientnet_b0, and resnet50.
    """
    SUPPORTED_BACKBONES = ("mobilenet_v3_small", "efficientnet_b0", "resnet50")

    def __init__(self, backbone_name: str = "mobilenet_v3_small", num_classes: int = 3, pretrained: bool = True, dropout_rate: float = 0.25):
        super().__init__()
        self.backbone_name = backbone_name
        from torchvision import models

        if backbone_name == "mobilenet_v3_small":
            weights = models.MobileNet_V3_Small_Weights.DEFAULT if pretrained else None
            net = models.mobilenet_v3_small(weights=weights)
            in_features = net.classifier[3].in_features
            net.classifier[2] = nn.Dropout(p=dropout_rate)
            net.classifier[3] = nn.Linear(in_features, num_classes)
        elif backbone_name == "efficientnet_b0":
            weights = models.EfficientNet_B0_Weights.DEFAULT if pretrained else None
            net = models.efficientnet_b0(weights=weights)
            in_features = net.classifier[1].in_features
            net.classifier = nn.Sequential(
                nn.Dropout(p=dropout_rate, inplace=True),
                nn.Linear(in_features, num_classes),
            )
        elif backbone_name == "resnet50":
            weights = models.ResNet50_Weights.DEFAULT if pretrained else None
            net = models.resnet50(weights=weights)
            in_features = net.fc.in_features
            net.fc = nn.Sequential(
                nn.Dropout(p=dropout_rate),
                nn.Linear(in_features, num_classes),
            )
        else:
            raise ValueError(f"Unsupported backbone: {backbone_name}")

        self.net = net

    def unfreeze_top_blocks(self):
        """Freeze early layers and unfreeze only the top feature stage + classifier head."""
        for p in self.net.parameters():
            p.requires_grad = False

        if self.backbone_name == "mobilenet_v3_small":
            for p in self.net.features[-3:].parameters():
                p.requires_grad = True
            for p in self.net.classifier.parameters():
                p.requires_grad = True
        elif self.backbone_name == "efficientnet_b0":
            for p in self.net.features[-2:].parameters():
                p.requires_grad = True
            for p in self.net.classifier.parameters():
                p.requires_grad = True
        elif self.backbone_name == "resnet50":
            for p in self.net.layer4.parameters():
                p.requires_grad = True
            for p in self.net.fc.parameters():
                p.requires_grad = True

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.net(x)
