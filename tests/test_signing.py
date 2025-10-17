from src import generator


def test_sign_and_verify_hmac():
    key = b'secret-key-123'
    data = 'user:alice;role:admin'
    signed = generator.sign_payload_hmac(data, key, algo='sha256')
    assert '.' in signed

    payload = generator.verify_signed_payload(signed, key, algo='sha256')
    assert payload['data'] == data


def test_signed_qr_payload(tmp_path):
    key = b'secret-key-abc'
    data = 'document:42;sigtest'
    signed = generator.sign_payload_hmac(data, key)

    out = tmp_path / 'signed_qr.png'
    png = generator.generate_qr(signed, out_path=str(out), size=300)
    assert out.exists()
    assert png[:8] == b'\x89PNG\r\n\x1a\n'
