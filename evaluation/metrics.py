"""Evaluation framework: run on an independently labelled, patient-level-split test set."""
import numpy as np
from sklearn.metrics import (confusion_matrix, f1_score, balanced_accuracy_score, roc_auc_score)

def classification_report(y_true, y_prob, labels):
    y_true = np.asarray(y_true); y_prob = np.asarray(y_prob); y_pred = y_prob.argmax(1)
    cm = confusion_matrix(y_true, y_pred, labels=range(len(labels)))
    sens, spec = {}, {}
    for i, l in enumerate(labels):
        tp = cm[i, i]; fn = cm[i].sum() - tp; fp = cm[:, i].sum() - tp; tn = cm.sum() - tp - fn - fp
        sens[l] = tp / (tp + fn) if tp + fn else None; spec[l] = tn / (tn + fp) if tn + fp else None
    try: auroc = roc_auc_score(y_true, y_prob, multi_class="ovr")
    except ValueError: auroc = None
    return {"n": int(len(y_true)), "class_counts": np.bincount(y_true, minlength=len(labels)).tolist(),
            "balanced_accuracy": balanced_accuracy_score(y_true, y_pred), "macro_f1": f1_score(y_true, y_pred, average="macro"),
            "sensitivity": sens, "specificity": spec, "auroc_ovr": auroc, "ece": expected_calibration_error(y_true, y_prob),
            "confusion_matrix": cm.tolist()}

def expected_calibration_error(y_true, y_prob, bins=10):
    conf = y_prob.max(1); ok = (y_prob.argmax(1) == y_true).astype(float); e = 0.0
    for lo in np.linspace(0, 1, bins, endpoint=False):
        m = (conf > lo) & (conf <= lo + 1 / bins)
        if m.any(): e += m.mean() * abs(ok[m].mean() - conf[m].mean())
    return float(e)

def dice(a, b):
    a, b = a.astype(bool), b.astype(bool); s = a.sum() + b.sum()
    return 1.0 if s == 0 else float(2 * (a & b).sum() / s)

def iou(a, b):
    a, b = a.astype(bool), b.astype(bool); u = (a | b).sum()
    return 1.0 if u == 0 else float((a & b).sum() / u)

def assert_no_leakage(train_ids, val_ids, test_ids):
    """IDs must be PATIENT ids, not image ids."""
    t, v, s = set(train_ids), set(val_ids), set(test_ids)
    if t & v or t & s or v & s: raise ValueError(f"Patient leakage: {len((t&v)|(t&s)|(v&s))} shared ids")
