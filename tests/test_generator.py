import os
from src import generator


def test_generate_qr_png(tmp_path):
    out = tmp_path / "test_qr.png"
    b = generator.generate_qr('hello', out_path=str(out), size=200, as_svg=False)
    assert out.exists()
    assert b[:8] == b'\x89PNG\r\n\x1a\n'


def test_generate_qr_svg(tmp_path):
    out = tmp_path / "test_qr.svg"
    b = generator.generate_qr('hello', out_path=str(out), size=200, as_svg=True)
    assert out.exists()
    assert b.startswith(b'<?xml') or b.startswith(b'<svg')


def test_generate_code128_png(tmp_path):
    out = tmp_path / "test_code.png"
    b = generator.generate_code128('ABC123', out_path=str(out), as_svg=False)
    assert out.exists()
    assert b[:8] == b'\x89PNG\r\n\x1a\n'
