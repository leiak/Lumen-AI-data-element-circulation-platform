"""敏感字段加密与脱敏。

证件号、手机号、统一社会信用代码采用「密文列 + 脱敏列」双列存储：
- 密文：SM4-ECB 确定性加密（同明文同密文，支撑唯一约束查重）。
- 脱敏：仅用于展示与日志，禁止反向解密。
"""

from __future__ import annotations

import base64
import binascii

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .config import get_settings

try:  # 优先使用国密 SM4
    from gmssl.sm4 import SM4_DECRYPT, SM4_ENCRYPT, CryptSM4

    _HAS_GMSSL = True
except Exception:  # noqa: BLE001 - 未安装时退化为 AES-256-ECB
    _HAS_GMSSL = False


def _key() -> bytes:
    raw = get_settings().sm4_key
    try:
        data = binascii.unhexlify(raw)
    except (binascii.Error, ValueError):
        data = raw.encode("utf-8")
    return (data * 32)[:32] if len(data) < 16 else data[:32]


def _pad(data: bytes, block: int = 16) -> bytes:
    padding = block - len(data) % block
    return data + bytes([padding]) * padding


def _unpad(data: bytes, block: int = 16) -> bytes:
    if not data:
        return data
    padding = data[-1]
    return data[:-padding] if 0 < padding <= block else data


def _sm4_ecb(data: bytes, encrypt: bool) -> bytes:
    cipher = CryptSM4()
    mode = SM4_ENCRYPT if encrypt else SM4_DECRYPT
    cipher.set_key(_key()[:16], mode)
    return cipher.crypt_ecb(_pad(data) if encrypt else data)


def _aes_ecb(data: bytes, encrypt: bool) -> bytes:
    cipher = Cipher(algorithms.AES(_key()), modes.ECB())
    worker = cipher.encryptor() if encrypt else cipher.decryptor()
    payload = _pad(data) if encrypt else data
    return worker.update(payload) + worker.finalize()


def encrypt_field(plain: str | None) -> str | None:
    """确定性加密并 Base64 编码，空值原样返回。"""

    if plain is None or plain == "":
        return None
    raw = plain.encode("utf-8")
    encrypted = _sm4_ecb(raw, True) if _HAS_GMSSL else _aes_ecb(raw, True)
    return base64.b64encode(encrypted).decode("ascii")


def decrypt_field(cipher_text: str | None) -> str | None:
    """解密（仅服务端内部使用，禁止输出到接口与日志）。"""

    if not cipher_text:
        return None
    try:
        raw = base64.b64decode(cipher_text.encode("ascii"))
        decrypted = _sm4_ecb(raw, False) if _HAS_GMSSL else _aes_ecb(raw, False)
        return _unpad(decrypted).decode("utf-8")
    except Exception:  # noqa: BLE001 - 历史数据或换钥
        return None


def mask_id_card(value: str | None) -> str | None:
    """证件号脱敏：保留前 6 后 4。"""

    if not value:
        return value
    if len(value) <= 10:
        return value[:2] + "*" * max(len(value) - 4, 0) + value[-2:]
    return f"{value[:6]}{'*' * (len(value) - 10)}{value[-4:]}"


def mask_mobile(value: str | None) -> str | None:
    """手机号脱敏：138****5678。"""

    if not value:
        return value
    if len(value) < 7:
        return "*" * len(value)
    return f"{value[:3]}****{value[-4:]}"


def mask_uscc(value: str | None) -> str | None:
    """统一社会信用代码脱敏：保留前 4 后 4。"""

    if not value:
        return value
    if len(value) <= 8:
        return value[:2] + "*" * max(len(value) - 4, 0) + value[-2:]
    return f"{value[:4]}{'*' * (len(value) - 8)}{value[-4:]}"


def mask_name(value: str | None) -> str | None:
    """姓名脱敏：保留首字。"""

    if not value:
        return value
    return value[0] + "*" * max(len(value) - 1, 1)


def mask_secret(value: str | None) -> str | None:
    """通用密钥类脱敏。"""

    if not value:
        return value
    if len(value) <= 6:
        return "*" * len(value)
    return f"{value[:3]}{'*' * (len(value) - 6)}{value[-3:]}"
