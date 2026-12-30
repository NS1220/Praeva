# PRAEVA: Disease Detection and Prevention (by Nischit Shrestha)
Research prototype.

Research prototype. Not a medical device. Not clinically validated.

## Gemini (free tier) setup
1. Create a key at https://aistudio.google.com/apikey
2. In `.env` set `GEMINI_API_KEY=<your key>` (model defaults to `gemini-3.5-flash`, a GA model ID in Google's docs as of Dec 2026).
3. `pip install google-genai`, restart `python app.py`, open Settings and press "Test connection".
Free-tier content may be used by Google to improve its products: do not submit real personal health information.

## Run
    pip install -r requirements.txt
    cp .env.example .env        # add keys AND model IDs (verify IDs in each provider's docs)
    cd backend && python app.py # open http://127.0.0.1:5000
Docker: `docker build -t medai . && docker run -p 5000:5000 --env-file .env medai`

## API
- GET  /api/status                         provider + imaging model status
- POST /api/assess[?provider=]             PatientInput -> Assessment (emergency rules run first)
- GET/DELETE /api/assessments[/id]         saved history (only saved with consent)
- POST /api/imaging/upload                 multipart `files` (DICOM series or NIfTI) -> session + geometry
- GET  /api/imaging/<sid>/slice/<plane>/<i>?center=&width=   PNG slice
- POST /api/imaging/<sid>/classify?slice=  runs imaging model, or reports "not loaded"
- DELETE /api/imaging/<sid>                deletes the scan

## Done in this version
- 3D anatomy tab (Three.js): 8 real reference organ meshes from BodyParts3D (CC BY-SA 2.1 JP, attribution in frontend/assets/anatomy/ATTRIBUTION.txt), layer toggles, opacity, cross-section clipping.
  Brain (69/115 sub-structures) and heart (20/35) are partial; liver, pancreas, kidneys, lungs are whole-organ meshes. Average adult male reference, not patient anatomy.
- Scan surface reconstruction: marching cubes in millimetres from voxel spacing. Mode `isosurface` is an intensity surface, NOT an organ segmentation. Mode `mask` returns 409 until a segmentation model exists.
- training/train_segmentation.py: MONAI SegResNet for MSD Task01_BrainTumour with patient-level split. WRITTEN, NEVER RUN.

## Not done, and why
- No dataset was downloaded and no model was trained: this build environment can reach only GitHub (BraTS/MSD/TCIA/Zenodo/Hugging Face are blocked), and has 1 CPU, 3 GB RAM, no GPU. There are therefore no performance numbers.
- Segmentation-driven organ/tumour surfaces, overlays and the classifier stay disabled until weights exist (run the training script, set BRAIN_MRI_MODEL_PATH / add mask inference).
- Not implemented: auth, encryption at rest, RAG over WHO/NIH/NHS/CDC, Cornerstone3D, measurement tools, PostgreSQL, heart/lung/liver/kidney models.
- The 3D viewer was syntax-checked but not rendered in a browser here.

- three.js r128 (MIT) is bundled in frontend/vendor/, so the 3D views need no internet.

## v3 notes
- 24 BodyParts3D structures (organs, vessels, digestive tract, spinal cord, axial and limb skeleton), grouped by system, click-to-identify, isolate, cross-section. No meshes exist in BodyParts3D for thyroid, larynx or pulmonary trunk.
- Assessments require agreeing to the disclaimers (modal in the UI, enforced by the API: 403 without `accepted_disclaimers`).
- Anatomy 3D Atlas models were NOT used: they are proprietary (all rights reserved).

## v4 notes: Z-Anatomy atlas
- The 3D anatomy now uses the Z-Anatomy atlas (CC BY-SA, z-anatomy.com): 2,732 structures in 17 groups, converted from Startup.blend (Blender 3.5 file) with Blender 5 (bpy), Draco-compressed GLB in frontend/assets/anatomy/z/. Credit is shown under the viewer and in the footer; see frontend/assets/anatomy/ATTRIBUTION.txt.
- Curve-based vessels and nerves were converted to meshes. Large groups were simplified (e.g. muscles to about 35% of source polygons). Colours are approximated from the atlas materials, not the original shaders. Muscle origin/insertion markers, labels and reference geometry are not included.
- Full atlas is about 4.7M triangles; the default view loads about 1.2M. Switch groups on as needed on weaker GPUs.

## v6 notes: accounts and security
- Sign up / log in gate in front of the whole app (first name, last name, age 13+, sex, email, password, Terms and Conditions). The API rejects every request without a valid session.
- Passwords: HMAC-peppered then scrypt (werkzeug). Never stored or logged. 10+ characters, common passwords and names/emails rejected.
- Profile and saved assessments are encrypted at rest (Fernet/AES) with keys derived from APP_SECRET (auto-generated into .env on first run; BACK IT UP, losing it makes data unreadable). Emails are stored only as an HMAC for lookup plus inside the encrypted profile.
- Sessions: random token in an HttpOnly, SameSite=Lax cookie (Secure over HTTPS); only a hash is stored server-side; 2 h idle / 12 h absolute; CSRF token required on every state-changing call.
- Login rate limits, 15-minute lock after 5 failed attempts, generic error messages, timing equalisation for unknown emails.
- Scans and saved results are scoped to the owning account; scans are deleted on logout. "Delete my account" (Settings) removes profile, results and sessions.
- Security headers incl. Content-Security-Policy (DISABLE_CSP=1 to debug), no CORS.
- Not covered: email verification, password reset, 2FA, backups, TLS (use HTTPS via a reverse proxy when hosting), a lawyer-reviewed Terms text.
