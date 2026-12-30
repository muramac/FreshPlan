"""Private LAN listener with a certificate pinned through the desktop QR."""

import pathlib, os, datetime
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


def certificate():
    path = pathlib.Path(os.getenv("PAIR_PATH", "/pair"))
    path.mkdir(exist_ok=True)
    key, cert = path / "server.key", path / "server.pem"
    if not (cert.exists() and key.exists()):
        private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "FreshPlan LAN")])
        today = datetime.datetime.now(datetime.timezone.utc)
        signed = (
            x509.CertificateBuilder()
            .subject_name(name)
            .issuer_name(name)
            .public_key(private.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(today - datetime.timedelta(days=1))
            .not_valid_after(today + datetime.timedelta(days=1825))
            .sign(private, hashes.SHA256())
        )
        key.write_bytes(
            private.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        key.chmod(0o600)
        cert.write_bytes(signed.public_bytes(serialization.Encoding.PEM))
    return key, cert


if __name__ == "__main__":
    import uvicorn

    key, cert = certificate()
    os.environ["MOBILE_ONLY"] = "1"
    uvicorn.run(
        "main:app",
        host="0.0.0.0",
        port=8443,
        ssl_keyfile=str(key),
        ssl_certfile=str(cert),
        access_log=False,
    )
