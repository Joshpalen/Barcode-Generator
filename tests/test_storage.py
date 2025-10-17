from src import storage
from pathlib import Path
import tempfile


def test_init_and_record(tmp_path):
    dbp = tmp_path / 'out' / 'db.sqlite'
    p = storage.init_db(path=dbp)
    assert Path(p).exists()
    storage.record_artifact('out/foo.png', 'qr', 'data123', signed=True, db_path=dbp)
    # open DB and check row
    import sqlite3
    conn = sqlite3.connect(str(dbp))
    c = conn.cursor()
    c.execute('SELECT path, kind, data, signed FROM artifacts')
    rows = c.fetchall()
    conn.close()
    assert len(rows) == 1
    assert rows[0][0] == 'out/foo.png'
    assert rows[0][1] == 'qr'
    assert rows[0][3] == 1
