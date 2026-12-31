"""Fresh TLS credentials for a single loopback test server."""

import ssl
import subprocess
from pathlib import Path


def server_context(directory: Path, *, rsa: bool = False) -> tuple[ssl.SSLContext, Path]:
    """Keep distinct trust roots per peer. Exercise RSA on explicit compatibility cases."""
    cert, key = directory / "cert.pem", directory / "key.pem"
    key_args = ["rsa:2048"] if rsa else ["ec", "-pkeyopt", "ec_paramgen_curve:prime256v1"]
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-newkey",
            *key_args,
            "-nodes",
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
            "-addext",
            "subjectAltName=DNS:localhost",
            "-keyout",
            str(key),
            "-out",
            str(cert),
        ],
        check=True,
        capture_output=True,
    )
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.minimum_version = ssl.TLSVersion.TLSv1_2
    context.load_cert_chain(cert, key)
    return context, cert
