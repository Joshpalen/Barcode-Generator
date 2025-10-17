import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional

DB_PATH = Path('out') / 'db.sqlite'


def unique_filename(kind: str, ext: str) -> str:
    """Return a unique filename placed under out/, combining kind, timestamp and random suffix."""
    from datetime import datetime
    import secrets
    stamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
    suffix = secrets.token_hex(4)
    fname = f"{kind}_{stamp}_{suffix}.{ext}"
    return str(Path('out') / fname)

_schema = '''
CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    path TEXT NOT NULL,
    kind TEXT NOT NULL,
    data TEXT,
    signed INTEGER DEFAULT 0,
    hash TEXT,
    deleted INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
'''


def init_db(path: Optional[Path] = None):
    p = path or DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    c = conn.cursor()
    c.executescript(_schema)
    conn.commit()
    conn.close()
    return p


def record_artifact(path: str, kind: str, data: str = None, signed: bool = False, db_path: Optional[Path] = None):
    p = db_path or DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    c = conn.cursor()
    c.execute('INSERT INTO artifacts (path, kind, data, signed, created_at) VALUES (?, ?, ?, ?, ?)',
              (path, kind, data, int(bool(signed)), datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return True


def _compute_hash(content: bytes) -> str:
    import hashlib
    h = hashlib.sha256()
    h.update(content)
    return h.hexdigest()


def migrate_schema(path: Optional[Path] = None):
    """Add missing columns if older schema exists."""
    p = path or DB_PATH
    if not p.exists():
        return init_db(p)
    conn = sqlite3.connect(str(p))
    c = conn.cursor()
    # check for 'deleted' column
    c.execute("PRAGMA table_info(artifacts)")
    cols = [r[1] for r in c.fetchall()]
    if 'deleted' not in cols:
        c.execute('ALTER TABLE artifacts ADD COLUMN deleted INTEGER DEFAULT 0')
    if 'hash' not in cols:
        c.execute('ALTER TABLE artifacts ADD COLUMN hash TEXT')
    conn.commit()
    conn.close()


def create_thumbnail(p: str, size: int = 160) -> Optional[str]:
    """Create a thumbnail PNG for the given image path and return its path."""
    try:
        from PIL import Image
        src = Path(p)
        if not src.exists():
            return None
        thumb_dir = src.parent / 'thumbs'
        thumb_dir.mkdir(exist_ok=True)
        thumb_path = thumb_dir / (src.stem + '_thumb.png')
        with Image.open(str(src)) as im:
            im.thumbnail((size, size))
            im.save(str(thumb_path), format='PNG')
        return str(thumb_path)
    except Exception:
        return None


def record_artifact(path: Optional[str] = None, kind: str = None, data: str = None, signed: bool = False, db_path: Optional[Path] = None, content_bytes: Optional[bytes] = None, ext: Optional[str] = None) -> str:
    """Record an artifact in the DB.

    If `content_bytes` is provided, this function will compute its hash and avoid
    storing duplicates (returns existing path). If `path` is provided (and no
    content_bytes), the file at `path` will be hashed and stored.

    Returns the stored file path.
    """
    p = db_path or DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(p))
    c = conn.cursor()
    c.executescript(_schema)

    if content_bytes is not None:
        h = _compute_hash(content_bytes)
        c.execute('SELECT path FROM artifacts WHERE hash=?', (h,))
        row = c.fetchone()
        if row:
            conn.close()
            return row[0]

        # choose filename and write
        if not path:
            path = unique_filename(kind or 'code', ext or 'png')
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        with open(path, 'wb') as f:
            f.write(content_bytes)

        c.execute('INSERT INTO artifacts (path, kind, data, signed, hash, created_at) VALUES (?, ?, ?, ?, ?, ?)',
                  (path, kind or '', data, int(bool(signed)), h, datetime.utcnow().isoformat()))
        conn.commit()
        conn.close()
        return path

    # fallback: existing behavior when content_bytes not provided
    existing_hash = None
    if path and Path(path).exists():
        with open(path, 'rb') as f:
            content = f.read()
            existing_hash = _compute_hash(content)
            c.execute('SELECT path FROM artifacts WHERE hash=?', (existing_hash,))
            row = c.fetchone()
            if row:
                conn.close()
                return row[0]

    c.execute('INSERT INTO artifacts (path, kind, data, signed, hash, created_at) VALUES (?, ?, ?, ?, ?, ?)',
              (path or '', kind or '', data, int(bool(signed)), existing_hash, datetime.utcnow().isoformat()))
    conn.commit()
    conn.close()
    return path
