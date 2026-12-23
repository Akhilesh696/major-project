# Tomato Quality Grading — Model Comparison Report

Evaluated on the untouched `Testing_set` (**1275** images across `Fresh`, `Moderate`, `Spoiled`).

| Model | Accuracy | Macro Precision | Macro Recall | Macro F1 | Weighted F1 |
|---|---:|---:|---:|---:|---:|
| Baseline TomatoClassifierCNN (128x128) | 53.18% | 56.20% | 60.35% | 52.85% | 54.47% |
| MobileNetV3-Small 3-Class (224x224) | 79.84% | 76.40% | 72.08% | 72.54% | 77.64% |
| EfficientNetB0 3-Class (224x224) | 83.45% | 80.51% | 78.59% | 79.41% | 83.46% |
| ResNet50 3-Class (224x224) | 84.00% | 79.80% | 81.23% | 79.68% | 83.59% |

## Recommended Model
**ResNet50 3-Class (224x224)** (highest Macro-F1: **79.68%**, Accuracy: **84.00%**).


### Baseline TomatoClassifierCNN (128x128)
```
              precision    recall  f1-score   support

       Fresh     0.8994    0.4334    0.5849       743
    Moderate     0.3367    0.5526    0.4184       304
     Spoiled     0.4498    0.8246    0.5820       228

    accuracy                         0.5318      1275
   macro avg     0.5620    0.6035    0.5285      1275
weighted avg     0.6848    0.5318    0.5447      1275

Confusion Matrix (Fresh, Moderate, Spoiled):
[[322, 293, 128], [34, 168, 102], [2, 38, 188]]
```


### MobileNetV3-Small 3-Class (224x224)
```
              precision    recall  f1-score   support

       Fresh     0.8232    0.9650    0.8885       743
    Moderate     0.6747    0.3684    0.4766       304
     Spoiled     0.7941    0.8289    0.8112       228

    accuracy                         0.7984      1275
   macro avg     0.7640    0.7208    0.7254      1275
weighted avg     0.7826    0.7984    0.7764      1275

Confusion Matrix (Fresh, Moderate, Spoiled):
[[717, 23, 3], [146, 112, 46], [8, 31, 189]]
```


### EfficientNetB0 3-Class (224x224)
```
              precision    recall  f1-score   support

       Fresh     0.9034    0.9192    0.9113       743
    Moderate     0.6625    0.6974    0.6795       304
     Spoiled     0.8492    0.7412    0.7916       228

    accuracy                         0.8345      1275
   macro avg     0.8051    0.7859    0.7941      1275
weighted avg     0.8363    0.8345    0.8346      1275

Confusion Matrix (Fresh, Moderate, Spoiled):
[[683, 54, 6], [68, 212, 24], [5, 54, 169]]
```


### ResNet50 3-Class (224x224)
```
              precision    recall  f1-score   support

       Fresh     0.9126    0.9139    0.9132       743
    Moderate     0.7617    0.5888    0.6642       304
     Spoiled     0.7196    0.9342    0.8130       228

    accuracy                         0.8400      1275
   macro avg     0.7980    0.8123    0.7968      1275
weighted avg     0.8421    0.8400    0.8359      1275

Confusion Matrix (Fresh, Moderate, Spoiled):
[[679, 46, 18], [60, 179, 65], [5, 10, 213]]
```
