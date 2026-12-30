"""Key management and crypto helpers.
One master secret (APP_SECRET) is expanded with HKDF into separate keys for: encrypting stored data (Fernet/AES),
hashing emails for lookup (HMAC), and peppering passwords. Losing APP_SECRET makes stored data unreadable."""
import base64, hashlib, hmac, json, os, secrets, unicodedata
from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

_master = None
def init(env_path):
    global _master
    s = os.getenv("APP_SECRET", "").strip()
    if not s and os.getenv("PRODUCTION") == "1":
        raise SystemExit("APP_SECRET is not set. In production it must be provided as an environment variable (it cannot be saved to disk).")
    if not s:
        s = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode()
        try:
            new = not os.path.exists(env_path)
            with open(env_path, "a") as f:
                f.write(("" if new or open(env_path).read().endswith("\n") else "\n") + f"APP_SECRET={s}\n")
            os.chmod(env_path, 0o600)
            print("[security] Generated APP_SECRET and saved it to .env. BACK IT UP and never share it: without it stored data cannot be read.")
        except OSError:
            print("[security] WARNING: could not write .env. Using a temporary secret; accounts will be unreadable after restart.")
        os.environ["APP_SECRET"] = s
    try: _master = base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))
    except Exception: raise SystemExit("APP_SECRET in .env is not valid. Delete that line to generate a new one (existing accounts would become unreadable).")
    if len(_master) < 32: raise SystemExit("APP_SECRET is too short (needs 32 bytes).")

def _k(label): return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=label).derive(_master)
_f = None
def _fernet():
    global _f
    if _f is None: _f = Fernet(base64.urlsafe_b64encode(_k(b"praeva-data-v1")))
    return _f
def enc_json(obj): return _fernet().encrypt(json.dumps(obj, separators=(",", ":")).encode())
def dec_json(tok):
    try: return json.loads(_fernet().decrypt(bytes(tok)))
    except InvalidToken: return None

def norm_email(e): return unicodedata.normalize("NFKC", e).strip().lower()
def email_hash(e): return hmac.new(_k(b"praeva-email-v1"), norm_email(e).encode(), hashlib.sha256).hexdigest()
def peppered(pw): return base64.b64encode(hmac.new(_k(b"praeva-pw-v1"), unicodedata.normalize("NFKC", pw).encode(), hashlib.sha256).digest()).decode()
def sha256(s): return hashlib.sha256(s.encode()).hexdigest()
def token(n=32): return secrets.token_urlsafe(n)
