"""Dedicated imaging model wrapper. Reports 'not loaded' honestly when no weights exist."""
import os, numpy as np

LABELS = ["glioma", "meningioma", "no_tumor", "pituitary"]  # must match the order used in training
MODEL_CARD = {"task": "classification only (no segmentation / no boundary)",
              "scope": "2D brain MRI slices, 4-class dataset scope",
              "validation": "Not provided. Add your own held-out metrics via evaluation/ before display."}
_model = None

def _load():
    global _model
    p = os.getenv("BRAIN_MRI_MODEL_PATH", "")
    if not p or not os.path.exists(p): return None
    import torch
    _model = torch.jit.load(p, map_location="cpu").eval()
    return _model

def status():
    return {"loaded": (_model or _load()) is not None, "model_card": MODEL_CARD}

def classify_slice(slice_u8: np.ndarray):
    m = _model or _load()
    if m is None:
        return {"available": False, "reason": "No trained model configured (set BRAIN_MRI_MODEL_PATH). No finding is reported."}
    import torch, torch.nn.functional as F
    t = torch.from_numpy(slice_u8.astype("float32") / 255.0)[None, None]
    t = F.interpolate(t, size=(224, 224), mode="bilinear").repeat(1, 3, 1, 1)
    with torch.no_grad(): p = torch.softmax(m(t), 1)[0].tolist()
    return {"available": True, "type": "classification", "probabilities_uncalibrated": dict(zip(LABELS, p)),
            "model_card": MODEL_CARD, "boundary": None,
            "notice": "Suspected finding only. Not a diagnosis. Radiologist review required. A 'no_tumor' output does not mean the brain is healthy."}
