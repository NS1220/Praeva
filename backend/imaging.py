"""Load DICOM series / NIfTI into a volume with geometry preserved. No pixel data is invented."""
import os, io, numpy as np, nibabel as nib, pydicom

ID_TAGS = ["PatientName","PatientID","PatientBirthDate","PatientAddress","InstitutionName","ReferringPhysicianName","AccessionNumber"]

class ImagingError(Exception): pass

def load_volume(paths):
    """Returns dict(volume[z,y,x] float32, spacing(x,y,z mm), orientation, modality, source)."""
    if not paths: raise ImagingError("No files provided")
    first = paths[0].lower()
    if first.endswith((".nii", ".nii.gz")):
        img = nib.load(paths[0])
        data = np.asanyarray(img.dataobj).astype(np.float32)
        if data.ndim == 4: data = data[..., 0]
        if data.ndim != 3: raise ImagingError("NIfTI must be 3D")
        sp = tuple(float(s) for s in img.header.get_zooms()[:3])
        vol = np.transpose(data, (2, 1, 0))
        return {"volume": vol, "spacing": sp, "orientation": "".join(nib.aff2axcodes(img.affine)),
                "modality": "unknown (NIfTI)", "source": "nifti", "metadata": {}}
    slices = []
    for p in paths:
        try: ds = pydicom.dcmread(p, force=False)
        except Exception: raise ImagingError(f"{os.path.basename(p)} is not a valid DICOM file")
        if not hasattr(ds, "PixelData"): continue
        slices.append(ds)
    if not slices: raise ImagingError("No DICOM image slices found")
    uids = {getattr(s, "SeriesInstanceUID", None) for s in slices}
    if len(uids) > 1: raise ImagingError("Files belong to more than one DICOM series; upload one series at a time")
    def pos(s):
        ipp = getattr(s, "ImagePositionPatient", None)
        return float(ipp[2]) if ipp is not None else float(getattr(s, "InstanceNumber", 0))
    slices.sort(key=pos)
    arr = np.stack([s.pixel_array.astype(np.float32) * float(getattr(s, "RescaleSlope", 1)) + float(getattr(s, "RescaleIntercept", 0)) for s in slices])
    ps = [float(v) for v in getattr(slices[0], "PixelSpacing", [1, 1])]
    zs = abs(pos(slices[1]) - pos(slices[0])) if len(slices) > 1 else float(getattr(slices[0], "SliceThickness", 1))
    meta = {k: str(getattr(slices[0], k)) for k in ("Modality","BodyPartExamined","SeriesDescription","Rows","Columns") if hasattr(slices[0], k)}
    return {"volume": arr, "spacing": (ps[1], ps[0], zs or 1.0), "orientation": str(list(getattr(slices[0], "ImageOrientationPatient", []))),
            "modality": meta.get("Modality", "unknown"), "source": "dicom", "metadata": meta}  # identifiers deliberately dropped

def summarize(v):
    z, y, x = v["volume"].shape
    return {"shape_zyx": [z, y, x], "spacing_mm_xyz": v["spacing"], "orientation": v["orientation"],
            "modality": v["modality"], "source": v["source"], "metadata": v["metadata"],
            "intensity_range": [float(v["volume"].min()), float(v["volume"].max())]}

def get_slice(vol, plane, index, center=None, width=None):
    a = vol
    n = {"axial": a.shape[0], "coronal": a.shape[1], "sagittal": a.shape[2]}[plane]
    index = max(0, min(int(index), n - 1))
    s = {"axial": a[index], "coronal": a[:, index, :], "sagittal": a[:, :, index]}[plane]
    lo, hi = (float(np.percentile(a, 1)), float(np.percentile(a, 99))) if center is None or width is None else (center - width / 2, center + width / 2)
    img = np.clip((s - lo) / max(hi - lo, 1e-6), 0, 1)
    return (img * 255).astype(np.uint8), n

def png_bytes(arr, spacing_ratio=1.0):
    import zlib, struct
    h, w = arr.shape
    raw = b"".join(b"\x00" + arr[r].tobytes() for r in range(h))
    def chunk(t, d): c = struct.pack(">I", len(d)) + t + d; return c + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b"")
