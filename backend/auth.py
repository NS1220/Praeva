import re, time, unicodedata, uuid
from flask import Blueprint, request, jsonify, g, make_response
from werkzeug.security import generate_password_hash, check_password_hash
import db, security

bp = Blueprint("auth", __name__)
TERMS_VERSION = "2026-12-30-v1"
COOKIE = "praeva_session"
IDLE, ABSOLUTE, LOCK_AFTER, LOCK_SECS = 2 * 3600, 12 * 3600, 5, 15 * 60
PUBLIC = {"/api/auth/signup", "/api/auth/login", "/api/auth/terms"}
TERMS = """PRAEVA TERMS AND CONDITIONS (version %s)

1. What PRAEVA is. PRAEVA is a research prototype for exploring preliminary health information and anatomy. It is not a medical device, does not diagnose, treat or prevent any condition, and is not a substitute for a qualified health professional.

2. Results may be inaccurate. Output from AI models and from any imaging model can be wrong, incomplete or out of date. Do not rely on it for medical decisions. In an emergency, contact your local emergency number.

3. Third-party AI providers. Text you submit for an assessment is sent to a third-party AI provider (for example Google Gemini). That provider may collect and store it and, depending on its plan, use it to improve its products. Do not enter names, contact details or other identifying information in assessments.

4. Your account data. When you sign up we store your first name, last name, age, sex and email address, and a salted, peppered hash of your password (never the password itself). Profile data is encrypted at rest. We use it only to operate your account and to pre-fill forms.

5. Saved results. Assessment results are saved only if you choose to save them, are encrypted at rest, and are visible only to your account.

6. Medical images. Scans you upload are processed in memory and temporary files on the server that runs PRAEVA, are visible only to your account, and are deleted when you delete the scan or log out.

7. Age. You must be at least 13 years old. If you are under 18, use PRAEVA only with the permission and supervision of a parent or guardian.

8. Your responsibilities. Provide accurate information, keep your password private, and do not upload data about other people without their permission.

9. Deleting your data. You can delete your account at any time from Settings. This permanently deletes your profile, saved results and sessions.

10. No warranty. PRAEVA is provided "as is" without warranties of any kind. To the extent permitted by law, the operator is not liable for any loss arising from its use.

11. Changes. These terms may change. You will be asked to accept updated terms when they do.

12. Anatomy models. 3D anatomy comes from Z-Anatomy (CC BY-SA, z-anatomy.com) and is generic reference anatomy, not your own anatomy.
""" % TERMS_VERSION

COMMON = set("""password passw0rd password1 password12 password123 password1234 123456789 1234567890 0123456789 12345678910 qwertyuiop qwerty123 qwertyuiop123 1q2w3e4r5t iloveyou123 letmein123 welcome123 admin12345 abc1234567 changeme123 football123 baseball123 monkey1234 dragon1234 sunshine123 princess123 master1234 trustno1234 login12345 passwort123 praeva12345""".split())
NAME_RX = re.compile(r"^[^\W\d_](?:[^\W\d_]|[ '’.-]){0,59}$")
EMAIL_RX = re.compile(r"^[A-Za-z0-9._%+'-]{1,64}@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}$")
SEX = {"female", "male", "intersex", "prefer_not_to_say"}
_DUMMY = generate_password_hash("dummy-password-for-timing")

def password_problem(pw, email, first, last):
    pw = unicodedata.normalize("NFKC", pw)
    if len(pw) < 10: return "Password must be at least 10 characters."
    if len(pw) > 128: return "Password must be at most 128 characters."
    low = pw.lower()
    if low in COMMON or len(set(low)) < 4 or low.isdigit(): return "That password is too easy to guess. Try a longer phrase."
    local = email.split("@")[0].lower()
    if (len(local) >= 4 and local in low) or (len(first) >= 3 and first.lower() in low) or (len(last) >= 3 and last.lower() in low):
        return "Your password must not contain your name or email."
    return None

def _clean(v, n=200): return unicodedata.normalize("NFKC", str(v or "")).strip()[:n]
def _new_session(uid):
    tok, csrf = security.token(), security.token(24)
    db.new_session(security.sha256(tok), uid, csrf)
    r = make_response()
    r.set_cookie(COOKIE, tok, max_age=ABSOLUTE, httponly=True, samesite="Lax", secure=request.is_secure, path="/")
    return r, csrf
def _user_json(row, csrf):
    p = db.profile_of(row)
    return {"user": {k: p.get(k) for k in ("first_name", "last_name", "age", "sex", "email")}, "csrf": csrf}

@bp.get("/api/auth/terms")
def terms(): return jsonify(version=TERMS_VERSION, text=TERMS)

@bp.post("/api/auth/signup")
def signup():
    d = request.get_json(silent=True) or {}
    first, last, email = _clean(d.get("first_name"), 60), _clean(d.get("last_name"), 60), security.norm_email(_clean(d.get("email"), 254))
    sex, pw = _clean(d.get("sex"), 30), str(d.get("password") or "")
    try: age = int(d.get("age"))
    except (TypeError, ValueError): return jsonify(error="Enter your age as a whole number."), 400
    if not NAME_RX.match(first) or not NAME_RX.match(last): return jsonify(error="Enter your first and last name (letters only)."), 400
    if not 13 <= age <= 120: return jsonify(error="You must be 13 or older to create an account."), 400
    if sex not in SEX: return jsonify(error="Choose an option for sex."), 400
    if not EMAIL_RX.match(email): return jsonify(error="Enter a valid email address."), 400
    if d.get("accepted_terms") is not True or d.get("terms_version") != TERMS_VERSION: return jsonify(error="You must agree to the Terms and Conditions to create an account."), 400
    prob = password_problem(pw, email, first, last)
    if prob: return jsonify(error=prob), 400
    uid = uuid.uuid4().hex
    try:
        db.create_user(uid, security.email_hash(email), dict(first_name=first, last_name=last, age=age, sex=sex, email=email),
                       generate_password_hash(security.peppered(pw), method="scrypt"), TERMS_VERSION)
    except Exception as e:
        if "UNIQUE" in str(e): return jsonify(error="We couldn't create that account. If you already have one, log in instead."), 409
        raise
    r, csrf = _new_session(uid); db.login_ok(uid)
    r.set_data(jsonify(_user_json(db.user_by_id(uid), csrf)).get_data()); r.mimetype = "application/json"; r.status_code = 201
    return r

@bp.post("/api/auth/login")
def login():
    d = request.get_json(silent=True) or {}
    email, pw = security.norm_email(_clean(d.get("email"), 254)), str(d.get("password") or "")[:256]
    row = db.user_by_email(security.email_hash(email)) if email else None
    bad = jsonify(error="Incorrect email or password."), 401
    if row and row["locked_until"] > time.time(): return jsonify(error="Too many failed attempts. Try again in a few minutes."), 429
    ok = check_password_hash(row["pw_hash"] if row else _DUMMY, security.peppered(pw))  # runs a hash either way to even out timing
    if not row or not ok:
        if row: db.login_failed(row["id"], LOCK_AFTER, LOCK_SECS)
        return bad
    db.login_ok(row["id"]); r, csrf = _new_session(row["id"])
    r.set_data(jsonify(_user_json(row, csrf)).get_data()); r.mimetype = "application/json"
    return r

@bp.post("/api/auth/logout")
def logout():
    tok = request.cookies.get(COOKIE)
    if tok: db.end_session(security.sha256(tok))
    on_logout = bp.on_logout
    if getattr(g, "user_id", None) and on_logout: on_logout(g.user_id)
    r = jsonify(ok=True); r.delete_cookie(COOKIE, path="/"); return r

@bp.get("/api/me")
def me(): return jsonify(_user_json(db.user_by_id(g.user_id), g.csrf))

@bp.delete("/api/account")
def delete_account():
    pw = str((request.get_json(silent=True) or {}).get("password") or "")[:256]
    row = db.user_by_id(g.user_id)
    if not check_password_hash(row["pw_hash"], security.peppered(pw)): return jsonify(error="Incorrect password."), 403
    if bp.on_logout: bp.on_logout(g.user_id)
    db.delete_user(g.user_id)
    r = jsonify(ok=True); r.delete_cookie(COOKIE, path="/"); return r

bp.on_logout = None

def guard():
    """Runs before every request: authenticates /api/*, enforces CSRF on state-changing calls."""
    p = request.path
    if not p.startswith("/api/") or p in PUBLIC: 
        if p in PUBLIC and request.method == "POST" and not request.is_json: return jsonify(error="Expected JSON."), 415
        return None
    tok = request.cookies.get(COOKIE)
    s = db.get_session(security.sha256(tok), IDLE, ABSOLUTE) if tok else None
    if not s: return jsonify(error="Please log in.", auth_required=True), 401
    g.user_id, g.csrf = s["user_id"], s["csrf"]
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        import hmac
        if not hmac.compare_digest(request.headers.get("X-CSRF-Token", ""), s["csrf"]): return jsonify(error="Security check failed. Reload the page."), 403
