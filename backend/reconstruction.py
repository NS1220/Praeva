"""Surface reconstruction from volumes/masks. Geometry is kept in millimetres using the scan's voxel spacing.
Two modes, never conflated:
  mask       : marching cubes on a segmentation mask produced by a trained model (anatomical / lesion surface)
  isosurface : marching cubes on raw intensity at a chosen level. NOT an organ segmentation; shows whatever
               tissue crosses that intensity (e.g. skin/skull/bone/contrast). Labelled as such in the UI."""
import io, numpy as np, trimesh
from skimage import measure, filters

class ReconError(Exception): pass

def _mesh(vol_zyx, level, spacing_xyz, step=1):
    sx, sy, sz = spacing_xyz
    if not (vol_zyx.min() < level < vol_zyx.max()): raise ReconError("Level is outside the intensity range of this scan")
    v, f, n, _ = measure.marching_cubes(vol_zyx, level=level, spacing=(sz, sy, sx), step_size=step, allow_degenerate=False)
    if len(f) == 0: raise ReconError("No surface found at this level")
    m = trimesh.Trimesh(vertices=v[:, ::-1], faces=f[:, ::-1], process=True)  # zyx -> xyz
    comps = m.split(only_watertight=False)
    if len(comps) > 1: m = max(comps, key=lambda c: len(c.faces))  # keep largest connected surface
    m.vertices -= m.bounds.mean(axis=0)
    return m

def isosurface(vol, spacing, level=None, max_faces=150000):
    lv = float(level) if level is not None else float(filters.threshold_otsu(vol[::2, ::2, ::2]))
    step = 1
    while True:
        m = _mesh(vol, lv, spacing, step)
        if len(m.faces) <= max_faces or step >= 4: break
        step += 1
    info = {"mode": "isosurface", "level": lv, "faces": int(len(m.faces)), "step_size": step, "units": "mm",
            "extent_mm": (m.bounds[1] - m.bounds[0]).round(1).tolist(),
            "notice": "Intensity isosurface. Not an organ segmentation and not an AI finding."}
    return m, info

def mask_surface(mask, spacing, label=1):
    mk = (mask == label).astype(np.float32)
    if mk.sum() == 0: raise ReconError("Mask is empty")
    m = _mesh(np.pad(mk, 1), 0.5, spacing)
    return m, {"mode": "mask", "label": label, "faces": int(len(m.faces)), "units": "mm",
               "volume_ml": float(mk.sum() * np.prod(spacing) / 1000.0),
               "notice": "Surface of a model-generated mask. Requires radiologist review."}

def to_glb(m):
    return m.export(file_type="glb")
