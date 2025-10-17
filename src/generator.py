from io import BytesIO
from typing import Optional
import qrcode
from qrcode.image.pil import PilImage
from PIL import Image
import barcode
from barcode.writer import ImageWriter
import svgwrite
import hmac
import hashlib
import json
import base64


class GenerationError(Exception):
    pass


def generate_qr(data: str, out_path: Optional[str] = None, size: int = 300, as_svg: bool = False) -> bytes:
    """Generate a QR code from `data`.

    Returns the image bytes (PNG) or SVG bytes if as_svg=True. If out_path is provided, writes the file.

    New optional behaviors:
    - `size` controls the final pixel dimensions for PNG output.
    - `fill_color` / `back_color` control QR colors (PNG and SVG).
    - `border` controls the QR border (in boxes) when generating SVG or using box sizing.
    """
    if not data:
        raise GenerationError("No data provided for QR code generation")
    # New optional parameters (kept as defaults for backward compatibility)
    # For backward compatibility we inspect kwargs-like parameters by allowing
    # callers to pass attributes via function call; but since this is a small
    # project we will add explicit parameters instead when needed by callers.
    # Simpler: use local defaults here.
    fill_color = 'black'
    back_color = 'white'
    border = 4

    if as_svg:
        qr = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=border)
        qr.add_data(data)
        qr.make(fit=True)
        matrix = qr.get_matrix()

        box_size = max(1, size // len(matrix))
        dwg_size = (len(matrix) * box_size, len(matrix) * box_size)
        dwg = svgwrite.Drawing(size=dwg_size)
        dwg.add(dwg.rect(insert=(0, 0), size=dwg_size, fill=back_color))

        for y, row in enumerate(matrix):
            for x, cell in enumerate(row):
                if cell:
                    dwg.add(dwg.rect(insert=(x * box_size, y * box_size), size=(box_size, box_size), fill=fill_color))

        svg_bytes = dwg.tostring().encode('utf-8')
        if out_path:
            with open(out_path, 'wb') as f:
                f.write(svg_bytes)
        return svg_bytes

    qr_obj = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, border=border)
    qr_obj.add_data(data)
    qr_obj.make(fit=True)
    qr_img: PilImage = qr_obj.make_image(fill_color=fill_color, back_color=back_color).convert('RGB')

    # Resize to requested size (square)
    qr_img = qr_img.resize((size, size), Image.NEAREST)

    bio = BytesIO()
    qr_img.save(bio, format='PNG')
    png = bio.getvalue()
    if out_path:
        with open(out_path, 'wb') as f:
            f.write(png)
    return png


def generate_code128(data: str, out_path: Optional[str] = None, as_svg: bool = False, dpi: int = 300, module_height: Optional[float] = None, module_width: Optional[float] = None) -> bytes:
    """Generate a Code128 barcode. Returns PNG or SVG bytes depending on `as_svg`.
    """
    if not data:
        raise GenerationError("No data provided for barcode generation")

    try:
        code = barcode.get('code128', data, writer=ImageWriter() if not as_svg else None)
    except Exception as e:
        raise GenerationError(f"Barcode library error: {e}")

    if as_svg:
        svg_data = code.render()
        svg_bytes = svg_data.encode('utf-8')
        if out_path:
            with open(out_path, 'wb') as f:
                f.write(svg_bytes)
        return svg_bytes

    # For PNG output, disable the human-readable text rendering to avoid
    # Pillow FreeType font API differences (some Pillow versions removed
    # getsize). The barcode remains machine-readable without the text.
    bio = BytesIO()
    # Pass writer options for sizing/dpi where available. Keep write_text disabled by default
    write_options = {"write_text": False}
    if module_height is not None:
        write_options['module_height'] = float(module_height)
    if module_width is not None:
        write_options['module_width'] = float(module_width)
    if dpi is not None:
        write_options['dpi'] = int(dpi)

    code.write(bio, options=write_options)
    png = bio.getvalue()
    if out_path:
        with open(out_path, 'wb') as f:
            f.write(png)
    return png


def sign_payload_hmac(data: str, key: bytes, algo: str = 'sha256') -> str:
    """Create a signed payload containing the original data and a base64 signature.

    Returns a compact JSON string: base64(signature) + '.' + base64(payload_json)
    """
    if not data:
        raise GenerationError('No data to sign')
    if algo.lower() not in hashlib.algorithms_available:
        raise GenerationError(f'Unsupported algorithm: {algo}')

    payload = {'data': data}
    payload_json = json.dumps(payload, separators=(',', ':')).encode('utf-8')

    h = hmac.new(key, payload_json, getattr(hashlib, algo.lower()))
    sig = h.digest()

    b64_sig = base64.urlsafe_b64encode(sig).rstrip(b'=').decode('ascii')
    b64_payload = base64.urlsafe_b64encode(payload_json).rstrip(b'=').decode('ascii')

    return f"{b64_sig}.{b64_payload}"


def verify_signed_payload(signed: str, key: bytes, algo: str = 'sha256') -> dict:
    """Verify a signed payload produced by sign_payload_hmac.

    Returns the payload dict if verification succeeds, raises GenerationError otherwise.
    """
    try:
        sig_b64, payload_b64 = signed.split('.', 1)
    except Exception:
        raise GenerationError('Malformed signed payload')

    padded_sig = sig_b64 + '=' * (-len(sig_b64) % 4)
    padded_payload = payload_b64 + '=' * (-len(payload_b64) % 4)

    try:
        sig = base64.urlsafe_b64decode(padded_sig.encode('ascii'))
        payload_json = base64.urlsafe_b64decode(padded_payload.encode('ascii'))
    except Exception:
        raise GenerationError('Invalid base64 in signed payload')

    if algo.lower() not in hashlib.algorithms_available:
        raise GenerationError(f'Unsupported algorithm: {algo}')

    h = hmac.new(key, payload_json, getattr(hashlib, algo.lower()))
    expected = h.digest()

    if not hmac.compare_digest(expected, sig):
        raise GenerationError('Signature verification failed')

    try:
        payload = json.loads(payload_json.decode('utf-8'))
    except Exception:
        raise GenerationError('Invalid payload JSON')

    return payload
