Barcode & QR Generator

This small Python project generates QR codes and barcodes (EAN/Code128) as PNG or SVG files. It's intended as a starting point for access credentials, document signature info, or tracking identifiers.

Usage (after installing requirements):

# Generate a QR code
python -m src.cli qr --data "Hello, world" --out ./hello_qr.png --size 400

# Generate a Code128 barcode
python -m src.cli barcode --data "ABC123" --out ./code128.png

Files
- `src/generator.py` - QR and barcode generation functions
- `src/cli.py` - Command-line wrapper
- `tests/test_generator.py` - pytest tests

Output folder
- The CLI now writes generated files to an `out/` directory by default when `--out` is not provided. This helps keep generated artifacts in one place for optional tracking or later ingestion into a database. The `out/` folder is ignored by `.gitignore` to avoid accidentally committing generated images.

Next steps
- Add credential templates
- Add database or signed payloads
- Add web UI

Deployment & Docker
- A simple Dockerfile is included. Build with:

```
docker build -t barcode-generator:latest .
```

- Run with environment variables for signing and admin access:

```
docker run -p 5000:5000 -e SERVER_SIGN_KEY='your-server-key' -e ADMIN_TOKEN='a-secret' barcode-generator:latest
```

Artifacts & DB
- Generated artifacts are saved under `out/` with unique filenames and recorded in `out/db.sqlite` (SQLite). Use the `/artifacts` admin page to list and download stored items (requires `ADMIN_TOKEN`).

Security
- Do not expose `SERVER_SIGN_KEY` or `ADMIN_TOKEN` publicly. For production use run behind TLS and use a real secrets manager.
