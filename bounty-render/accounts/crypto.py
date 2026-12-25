import base64, hashlib, json, secrets
from cryptography.fernet import Fernet
from django.conf import settings
from django.utils.crypto import constant_time_compare, salted_hmac


def _f():
    return Fernet(base64.urlsafe_b64encode(hashlib.sha256(settings.FIELD_KEY.encode()).digest()))


encrypt = lambda s: _f().encrypt(s.encode()).decode()
decrypt = lambda s: _f().decrypt(s.encode()).decode()
encrypt_bytes = lambda b: _f().encrypt(b)
decrypt_bytes = lambda b: _f().decrypt(b)
seal = lambda d: encrypt(json.dumps(d, ensure_ascii=False))
unseal = lambda s: json.loads(decrypt(s))
new_code = lambda: f"{secrets.randbelow(10**6):06d}"
digest = lambda salt, code: salted_hmac(f"shats.{salt}", code, algorithm="sha256").hexdigest()
same = constant_time_compare
