"""3D brain-tumour segmentation (MONAI SegResNet) for the Medical Segmentation Decathlon Task01_BrainTumour
(BraTS-derived, CC BY-SA 4.0). STATUS: written but NOT RUN. It needs the dataset (download from
medicaldecathlon.com, ~7 GB), `pip install torch monai nibabel`, and ideally a GPU. No metrics exist yet.
Usage: python train_segmentation.py --data /path/Task01_BrainTumour --epochs 100"""
import argparse, json, os, random, torch
from monai.apps.utils import get_logger
from monai.data import CacheDataset, DataLoader, decollate_batch
from monai.losses import DiceLoss
from monai.metrics import DiceMetric
from monai.networks.nets import SegResNet
from monai.inferers import sliding_window_inference
from monai import transforms as T

ap = argparse.ArgumentParser(); ap.add_argument("--data", required=True); ap.add_argument("--epochs", type=int, default=100)
ap.add_argument("--out", default="../models"); ap.add_argument("--seed", type=int, default=0); a = ap.parse_args()
random.seed(a.seed); torch.manual_seed(a.seed)
cases = json.load(open(os.path.join(a.data, "dataset.json")))["training"]  # one case == one patient -> case-level split == patient-level
random.shuffle(cases); n = len(cases); tr, va, te = cases[:int(.7*n)], cases[int(.7*n):int(.85*n)], cases[int(.85*n):]
json.dump({"train": tr, "val": va, "test": te}, open(os.path.join(a.out, "split.json"), "w"))  # frozen test split; never used here
fix = lambda c: {"image": os.path.join(a.data, c["image"]), "label": os.path.join(a.data, c["label"])}
common = [T.LoadImaged(keys=["image", "label"]), T.EnsureChannelFirstd(keys=["image", "label"]), T.Orientationd(keys=["image", "label"], axcodes="RAS"),
          T.Spacingd(keys=["image", "label"], pixdim=(1, 1, 1), mode=("bilinear", "nearest")), T.NormalizeIntensityd(keys="image", nonzero=True, channel_wise=True)]
# MSD labels: 1 edema, 2 non-enhancing, 3 enhancing -> single "whole tumour" channel for a first model
wt = T.Lambdad(keys="label", func=lambda x: (x > 0).float())
train_t = T.Compose(common + [wt, T.RandSpatialCropd(keys=["image", "label"], roi_size=(128, 128, 128), random_size=False),
                              T.RandFlipd(keys=["image", "label"], prob=.5, spatial_axis=0), T.RandScaleIntensityd(keys="image", factors=.1, prob=.5)])
val_t = T.Compose(common + [wt])
dev = "cuda" if torch.cuda.is_available() else "cpu"
model = SegResNet(blocks_down=[1, 2, 2, 4], blocks_up=[1, 1, 1], init_filters=16, in_channels=4, out_channels=1, dropout_prob=.2).to(dev)
loss_f = DiceLoss(sigmoid=True); opt = torch.optim.AdamW(model.parameters(), 1e-4, weight_decay=1e-5)
dm = DiceMetric(include_background=True, reduction="mean"); post = T.Compose([T.Activations(sigmoid=True), T.AsDiscrete(threshold=.5)])
tl = DataLoader(CacheDataset([fix(c) for c in tr], train_t, cache_rate=.1), batch_size=1, shuffle=True)
vl = DataLoader(CacheDataset([fix(c) for c in va], val_t, cache_rate=.1), batch_size=1)
best = -1
for ep in range(a.epochs):
    model.train()
    for b in tl:
        opt.zero_grad(); l = loss_f(model(b["image"].to(dev)), b["label"].to(dev)); l.backward(); opt.step()
    model.eval(); dm.reset()
    with torch.no_grad():
        for b in vl:
            p = sliding_window_inference(b["image"].to(dev), (128, 128, 128), 1, model)
            dm([post(x) for x in decollate_batch(p)], decollate_batch(b["label"].to(dev)))
    d = dm.aggregate().item(); print(f"epoch {ep} val_dice {d:.4f}")
    if d > best: best = d; torch.save(model.state_dict(), os.path.join(a.out, "brain_wt_segresnet.pt"))
print("best validation dice (NOT a test result):", best)
