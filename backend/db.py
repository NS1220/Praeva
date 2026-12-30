import sqlite3, json, os, time
from security import enc_json, dec_json
PATH = os.getenv("DB_PATH", "medai.db")
SCHEMA = """
CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, email_hash TEXT UNIQUE NOT NULL, profile_enc BLOB NOT NULL, pw_hash TEXT NOT NULL,
  created REAL, terms_version TEXT, terms_at REAL, failed INTEGER DEFAULT 0, locked_until REAL DEFAULT 0, last_login REAL);
CREATE TABLE IF NOT EXISTS sessions(token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  csrf TEXT NOT NULL, created REAL, last_seen REAL);
CREATE TABLE IF NOT EXISTS assessments(id INTEGER PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created REAL, urgency TEXT, provider TEXT, result_enc BLOB);
"""
def conn():
    existed = os.path.exists(PATH)
    c = sqlite3.connect(PATH); c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    cols = [r[1] for r in c.execute("PRAGMA table_info(assessments)")]
    if cols and "user_id" not in cols: c.execute("DROP TABLE assessments")  # legacy plaintext, not tied to a user
    c.executescript(SCHEMA)
    if not existed:
        try: os.chmod(PATH, 0o600)
        except OSError: pass
    return c

def create_user(uid, ehash, profile, pw_hash, terms_version):
    with conn() as c:
        c.execute("INSERT INTO users(id,email_hash,profile_enc,pw_hash,created,terms_version,terms_at) VALUES(?,?,?,?,?,?,?)",
                  (uid, ehash, enc_json(profile), pw_hash, time.time(), terms_version, time.time()))
def user_by_email(ehash):
    with conn() as c: return c.execute("SELECT * FROM users WHERE email_hash=?", (ehash,)).fetchone()
def user_by_id(uid):
    with conn() as c: return c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
def profile_of(row): return dec_json(row["profile_enc"]) or {}
def login_failed(uid, lock_after, lock_secs):
    with conn() as c:
        f = c.execute("UPDATE users SET failed=failed+1 WHERE id=? RETURNING failed", (uid,)).fetchone()[0]
        if f >= lock_after: c.execute("UPDATE users SET locked_until=?, failed=0 WHERE id=?", (time.time() + lock_secs, uid))
def login_ok(uid):
    with conn() as c: c.execute("UPDATE users SET failed=0, locked_until=0, last_login=? WHERE id=?", (time.time(), uid))
def delete_user(uid):
    with conn() as c: c.execute("DELETE FROM users WHERE id=?", (uid,))
def new_session(thash, uid, csrf):
    with conn() as c: c.execute("INSERT INTO sessions VALUES(?,?,?,?,?)", (thash, uid, csrf, time.time(), time.time()))
def get_session(thash, idle, absolute):
    with conn() as c:
        s = c.execute("SELECT * FROM sessions WHERE token_hash=?", (thash,)).fetchone(); now = time.time()
        if not s: return None
        if now - s["created"] > absolute or now - s["last_seen"] > idle:
            c.execute("DELETE FROM sessions WHERE token_hash=?", (thash,)); return None
        c.execute("UPDATE sessions SET last_seen=? WHERE token_hash=?", (now, thash)); return s
def end_session(thash):
    with conn() as c: c.execute("DELETE FROM sessions WHERE token_hash=?", (thash,))
def end_user_sessions(uid):
    with conn() as c: c.execute("DELETE FROM sessions WHERE user_id=?", (uid,))

def save_assessment(uid, urgency, provider, result):  # only after explicit consent; encrypted at rest
    with conn() as c:
        return c.execute("INSERT INTO assessments(user_id,created,urgency,provider,result_enc) VALUES(?,?,?,?,?)",
                         (uid, time.time(), urgency, provider, enc_json(result))).lastrowid
def list_assessments(uid):
    with conn() as c:
        return [dict(r) for r in c.execute("SELECT id,created,urgency,provider FROM assessments WHERE user_id=? ORDER BY id DESC LIMIT 50", (uid,))]
def delete_assessment(uid, i):
    with conn() as c: c.execute("DELETE FROM assessments WHERE id=? AND user_id=?", (i, uid))
