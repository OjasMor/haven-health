"""Per-connection key material for Epic's native patient JWT bearer flow.

Only the public JWK goes into registration. The private PKCS#8 encoding is for
the encrypted vault, never the public catalog, UI, logs or portable backup.
"""
from __future__ import annotations

import base64
import json
import time
import uuid

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

JWT_GRANT = "urn:ietf:params:oauth:grant-type:jwt-bearer"


def _encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _number(value: int) -> str:
    return _encode(value.to_bytes((value.bit_length() + 7) // 8, "big"))


def new_key() -> tuple[dict, str]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public = key.public_key().public_numbers()
    jwk = {"kty": "RSA", "n": _number(public.n), "e": _number(public.e),
           "use": "sig", "alg": "RS256", "kid": str(uuid.uuid4())}
    private = key.private_bytes(serialization.Encoding.DER, serialization.PrivateFormat.PKCS8,
                                serialization.NoEncryption())
    return jwk, base64.b64encode(private).decode("ascii")


def assertion(device: dict, endpoint: str) -> str:
    """Sign a fresh, short-lived grant bound to this registration and token URL."""
    key = serialization.load_der_private_key(base64.b64decode(device["private"], validate=True), password=None)
    if not isinstance(key, rsa.RSAPrivateKey):
        raise ValueError
    now = int(time.time())
    header = {"alg": "RS256", "typ": "JWT", "kid": device["kid"]}
    claims = {"iss": device["client_id"], "sub": device["client_id"], "aud": endpoint,
              "iat": now, "nbf": now, "exp": now + 240, "jti": str(uuid.uuid4())}
    body = ".".join(_encode(json.dumps(part, separators=(",", ":")).encode()) for part in (header, claims))
    signature = key.sign(body.encode("ascii"), padding.PKCS1v15(), hashes.SHA256())
    return body + "." + _encode(signature)
