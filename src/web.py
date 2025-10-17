from flask import Flask, render_template, request, send_file, abort, jsonify
from io import BytesIO
from .generator import generate_qr, generate_code128, sign_payload_hmac, verify_signed_payload, GenerationError
import os
import base64
from .storage import init_db, record_artifact, unique_filename, DB_PATH, migrate_schema, create_thumbnail
from flask import session, redirect, url_for

app = Flask(__name__, template_folder='templates')
app.secret_key = os.environ.get('FLASK_SECRET', 'dev-secret')

# Optional server-side signing key (set SERVER_SIGN_KEY as an environment variable)
SERVER_SIGN_KEY = os.environ.get('SERVER_SIGN_KEY')
ADMIN_TOKEN = os.environ.get('ADMIN_TOKEN')


@app.route('/', methods=['GET', 'POST'])
def index():
    result = None
    error = None
    if request.method == 'POST':
        kind = request.form.get('kind')
        data = request.form.get('data', '')
        sign_key = request.form.get('sign_key') or None
        sig_alg = request.form.get('sig_alg') or 'sha256'
        out_format = request.form.get('format') or 'png'
        preview = request.form.get('preview') == 'on'

        try:
            payload = data
            # Prefer server-side key if set and checkbox 'use_server_key' provided
            use_server = request.form.get('use_server_key') == 'on'
            if use_server and SERVER_SIGN_KEY:
                payload = sign_payload_hmac(data, SERVER_SIGN_KEY.encode('utf-8'), algo=sig_alg)
            elif sign_key:
                payload = sign_payload_hmac(data, sign_key.encode('utf-8'), algo=sig_alg)

            if kind == 'qr':
                img_bytes = generate_qr(payload, size=400, as_svg=(out_format == 'svg'))
            else:
                img_bytes = generate_code128(payload, as_svg=(out_format == 'svg'))

            if preview:
                # Return inline preview as base64 data URI for PNG/SVG
                if out_format == 'svg':
                    svg_text = img_bytes.decode('utf-8')
                    data_uri = 'data:image/svg+xml;utf8,' + svg_text
                    return render_template('index.html', error=None, result=data_uri, preview=True)
                else:
                    b64 = base64.b64encode(img_bytes).decode('ascii')
                    data_uri = 'data:image/png;base64,' + b64
                    return render_template('index.html', error=None, result=data_uri, preview=True)

            # Save to out/ with a unique filename and record in DB
            os.makedirs(os.path.join(os.getcwd(), 'out'), exist_ok=True)
            try:
                init_db()
                migrate_schema()
                path = record_artifact(kind=kind, data=payload, signed=(sign_key is not None or (use_server and SERVER_SIGN_KEY is not None)), content_bytes=img_bytes, ext=out_format)
                # create thumbnail if PNG
                if out_format == 'png':
                    create_thumbnail(path)
            except Exception:
                # fallback write
                path = unique_filename(kind, out_format)
                with open(path, 'wb') as f:
                    f.write(img_bytes)

            bio = BytesIO(img_bytes)
            mime = 'image/svg+xml' if out_format == 'svg' else 'image/png'
            return send_file(bio, mimetype=mime, as_attachment=True, download_name=f'{kind}.{out_format}')

        except GenerationError as e:
            error = str(e)
        except Exception as e:
            error = 'Unexpected error: ' + str(e)

    return render_template('index.html', error=error, result=result)


if __name__ == '__main__':
    app.run(debug=True)


@app.route('/verify', methods=['POST'])
def verify():
    token = request.form.get('token')
    key = request.form.get('key') or os.environ.get('SERVER_SIGN_KEY')
    algo = request.form.get('alg') or 'sha256'
    if not token or not key:
        return jsonify({'ok': False, 'error': 'token and key required'}), 400
    try:
        payload = verify_signed_payload(token, key.encode('utf-8'), algo=algo)
        return jsonify({'ok': True, 'payload': payload})
    except GenerationError as e:
        return jsonify({'ok': False, 'error': str(e)}), 400


@app.route('/artifacts', methods=['GET'])
def artifacts():
    # allow session-based login or token
    token = request.args.get('token') or request.headers.get('X-Admin-Token')
    if not ADMIN_TOKEN or (token != ADMIN_TOKEN and not session.get('admin')):
        return jsonify({'ok': False, 'error': 'admin token required'}), 403

    # Read DB and list artifacts with pagination
    import sqlite3
    p = DB_PATH
    if not os.path.exists(str(p)):
        return render_template('artifacts.html', artifacts=[])
    conn = sqlite3.connect(str(p))
    c = conn.cursor()
    # pagination
    page = int(request.args.get('page') or 1)
    per_page = int(request.args.get('per_page') or 25)
    offset = (page - 1) * per_page
    c.execute('SELECT id, path, kind, data, signed, hash, created_at, deleted FROM artifacts ORDER BY id DESC LIMIT ? OFFSET ?', (per_page, offset))
    rows = c.fetchall()
    conn.close()
    artifacts = []
    for r in rows:
        pid, path, kind, data_field, signed_f, hash_f, created_at, deleted_f = r
        thumb = None
        try:
            from pathlib import Path
            p = Path(path)
            thumb_candidate = p.parent / 'thumbs' / (p.stem + '_thumb.png')
            if thumb_candidate.exists():
                thumb = str(thumb_candidate)
        except Exception:
            thumb = None
        artifacts.append({'id': pid, 'path': path, 'kind': kind, 'data': data_field, 'signed': bool(signed_f), 'created_at': created_at, 'deleted': bool(deleted_f), 'thumb': thumb})
    return render_template('artifacts.html', artifacts=artifacts)


@app.route('/artifacts/permanent_delete', methods=['POST'])
def artifacts_permanent_delete():
    token = request.args.get('token') or request.headers.get('X-Admin-Token')
    if not ADMIN_TOKEN or token != ADMIN_TOKEN:
        return jsonify({'ok': False, 'error': 'admin token required'}), 403
    aid = request.form.get('id')
    if not aid:
        return jsonify({'ok': False, 'error': 'id required'}), 400
    import sqlite3, os
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    c.execute('SELECT path FROM artifacts WHERE id=?', (aid,))
    row = c.fetchone()
    if row:
        path = row[0]
        try:
            if os.path.exists(path):
                os.remove(path)
            # remove thumbnail
            from pathlib import Path
            thumb = Path(path).parent / 'thumbs' / (Path(path).stem + '_thumb.png')
            if thumb.exists():
                thumb.unlink()
        except Exception:
            pass
    c.execute('DELETE FROM artifacts WHERE id=?', (aid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})


@app.route('/api/artifacts', methods=['GET'])
def api_artifacts():
    token = request.args.get('token') or request.headers.get('X-Admin-Token')
    if not ADMIN_TOKEN or (token != ADMIN_TOKEN and not session.get('admin')):
        return jsonify({'ok': False, 'error': 'admin token required'}), 403
    import sqlite3
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    c.execute('SELECT id, path, kind, data, signed, hash, created_at, deleted FROM artifacts ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    artifacts = [{'id': r[0], 'path': r[1], 'kind': r[2], 'data': r[3], 'signed': bool(r[4]), 'hash': r[5], 'created_at': r[6], 'deleted': bool(r[7])} for r in rows]
    return jsonify({'ok': True, 'artifacts': artifacts})


@app.route('/api/artifacts.csv', methods=['GET'])
def api_artifacts_csv():
    import sqlite3, csv, io
    token = request.args.get('token') or request.headers.get('X-Admin-Token')
    if not ADMIN_TOKEN or (token != ADMIN_TOKEN and not session.get('admin')):
        return jsonify({'ok': False, 'error': 'admin token required'}), 403
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    c.execute('SELECT id, path, kind, data, signed, hash, created_at, deleted FROM artifacts ORDER BY id DESC')
    rows = c.fetchall()
    conn.close()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(['id','path','kind','data','signed','hash','created_at','deleted'])
    for r in rows:
        writer.writerow(r)
    return (buf.getvalue(), 200, {'Content-Type': 'text/csv'})


@app.route('/admin/login', methods=['GET','POST'])
def admin_login():
    if request.method == 'POST':
        token = request.form.get('token')
        if token and ADMIN_TOKEN and token == ADMIN_TOKEN:
            session['admin'] = True
            return redirect(url_for('artifacts'))
        return render_template('login.html', error='Invalid token')
    return render_template('login.html')


@app.route('/artifacts/delete', methods=['POST'])
def artifacts_delete():
    token = request.args.get('token') or request.headers.get('X-Admin-Token')
    if not ADMIN_TOKEN or token != ADMIN_TOKEN:
        return jsonify({'ok': False, 'error': 'admin token required'}), 403
    aid = request.form.get('id')
    if not aid:
        return jsonify({'ok': False, 'error': 'id required'}), 400
    import sqlite3
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    # soft-delete: set deleted flag
    c.execute('UPDATE artifacts SET deleted=1 WHERE id=?', (aid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})


@app.route('/artifacts/restore', methods=['POST'])
def artifacts_restore():
    token = request.args.get('token') or request.headers.get('X-Admin-Token')
    if not ADMIN_TOKEN or token != ADMIN_TOKEN:
        return jsonify({'ok': False, 'error': 'admin token required'}), 403
    aid = request.form.get('id')
    if not aid:
        return jsonify({'ok': False, 'error': 'id required'}), 400
    import sqlite3
    conn = sqlite3.connect(str(DB_PATH))
    c = conn.cursor()
    c.execute('UPDATE artifacts SET deleted=0 WHERE id=?', (aid,))
    conn.commit()
    conn.close()
    return jsonify({'ok': True})
