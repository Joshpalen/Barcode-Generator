import argparse
from pathlib import Path
from datetime import datetime
from .generator import generate_qr, generate_code128, GenerationError
from .storage import record_artifact, init_db


def main():
    parser = argparse.ArgumentParser(description='Barcode & QR generator')
    sub = parser.add_subparsers(dest='cmd')

    pqr = sub.add_parser('qr', help='Generate QR code')
    pqr.add_argument('--data', required=True)
    pqr.add_argument('--out', required=False)
    pqr.add_argument('--size', type=int, default=300)
    pqr.add_argument('--svg', action='store_true')
    pqr.add_argument('--sign-key', required=False, help='HMAC signing key (utf-8 string)')
    pqr.add_argument('--sig-alg', required=False, default='sha256', help='Signature algorithm (sha256, sha1, etc)')
    pqr.add_argument('--fill-color', required=False, default='black', help='QR fill color (PNG/SVG)')
    pqr.add_argument('--back-color', required=False, default='white', help='QR background color (PNG/SVG)')
    pqr.add_argument('--border', required=False, type=int, default=4, help='QR border size (boxes)')

    pbar = sub.add_parser('barcode', help='Generate Code128 barcode')
    pbar.add_argument('--data', required=True)
    pbar.add_argument('--out', required=False)
    pbar.add_argument('--svg', action='store_true')
    pbar.add_argument('--sign-key', required=False, help='HMAC signing key (utf-8 string)')
    pbar.add_argument('--sig-alg', required=False, default='sha256', help='Signature algorithm (sha256, sha1, etc)')
    pbar.add_argument('--dpi', required=False, type=int, default=300, help='Output DPI for PNG barcode')
    pbar.add_argument('--module-height', required=False, type=float, help='Barcode module/bar height (mm)')
    pbar.add_argument('--module-width', required=False, type=float, help='Barcode module width (mm)')

    args = parser.parse_args()

    try:
        if args.cmd == 'qr':
            data = args.data
            if args.sign_key:
                from .generator import sign_payload_hmac
                data = sign_payload_hmac(args.data, args.sign_key.encode('utf-8'), algo=args.sig_alg)

            # Ensure out/ directory exists and use it for default outputs
            out_dir = Path('out')
            out_dir.mkdir(parents=True, exist_ok=True)
            if args.out:
                out = args.out
            else:
                safe = ''.join(c for c in args.data if c.isalnum() or c in ('-', '_'))[:12] or 'code'
                stamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
                ext = 'svg' if args.svg else 'png'
                out = str(out_dir / f"qr_{safe}_{stamp}.{ext}")

            b = generate_qr(data, out_path=out, size=args.size, as_svg=args.svg)
            print(f"Wrote {out}")
            try:
                init_db()
                record_artifact(out, 'qr', data, signed=bool(args.sign_key))
            except Exception:
                pass
        elif args.cmd == 'barcode':
            data = args.data
            if args.sign_key:
                from .generator import sign_payload_hmac
                data = sign_payload_hmac(args.data, args.sign_key.encode('utf-8'), algo=args.sig_alg)

            out_dir = Path('out')
            out_dir.mkdir(parents=True, exist_ok=True)
            if args.out:
                out = args.out
            else:
                safe = ''.join(c for c in args.data if c.isalnum() or c in ('-', '_'))[:12] or 'code'
                stamp = datetime.utcnow().strftime('%Y%m%d%H%M%S')
                ext = 'svg' if args.svg else 'png'
                out = str(out_dir / f"barcode_{safe}_{stamp}.{ext}")

            b = generate_code128(data, out_path=out, as_svg=args.svg, dpi=args.dpi, module_height=args.module_height, module_width=args.module_width)
            print(f"Wrote {out}")
            try:
                init_db()
                record_artifact(out, 'barcode', data, signed=bool(args.sign_key))
            except Exception:
                pass
        else:
            parser.print_help()
    except GenerationError as e:
        print(f"Error: {e}")


if __name__ == '__main__':
    main()
