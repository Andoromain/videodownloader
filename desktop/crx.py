"""Fabrique un fichier CRX3 signé, le format d'extension de Chrome.

La clé est créée sur la machine de l'utilisateur : aucune clé commune n'est
distribuée, donc personne d'autre ne peut signer une fausse mise à jour.
"""
import hashlib
import io
import os
import struct
import subprocess
import zipfile

MAGIC = b"Cr24"
FORMAT_VERSION = 3
SIGNATURE_CONTEXT = b"CRX3 SignedData\x00"
ID_BYTES = 16
RSA_BITS = 2048
OPENSSL_TIMEOUT_S = 30
# Champs du message protobuf CrxFileHeader.
FIELD_RSA_PROOF = 2
FIELD_SIGNED_DATA = 10000
FIXED_DATE = (2020, 1, 1, 0, 0, 0)


class CrxError(Exception):
    """L'extension n'a pas pu être signée."""


def _openssl(*args, data=None):
    try:
        done = subprocess.run(["openssl", *args], input=data, check=True,
                              capture_output=True, timeout=OPENSSL_TIMEOUT_S)
    except FileNotFoundError as err:
        raise CrxError("openssl n'est pas installé") from err
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as err:
        raise CrxError("openssl n'a pas pu signer l'extension") from err
    return done.stdout


def new_private_key():
    return _openssl("genpkey", "-algorithm", "RSA", "-pkeyopt",
                    f"rsa_keygen_bits:{RSA_BITS}").decode("ascii")


def public_key(key_path):
    return _openssl("pkey", "-in", key_path, "-pubout", "-outform", "DER")


def _varint(value):
    encoded = b""
    while value > 0x7F:
        encoded += bytes([value & 0x7F | 0x80])
        value >>= 7
    return encoded + bytes([value])


def _field(number, content):
    return _varint(number << 3 | 2) + _varint(len(content)) + content


def extension_id(public):
    """Chrome écrit l'identifiant avec les lettres a à p."""
    digest = hashlib.sha256(public).hexdigest()[:ID_BYTES * 2]
    return "".join(chr(ord("a") + int(char, 16)) for char in digest)


def zip_folder(folder):
    """Archive identique à contenu égal : dates et ordre sont fixes."""
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for root, folders, names in os.walk(folder):
            folders.sort()
            for name in sorted(names):
                path = os.path.join(root, name)
                if os.path.islink(path):
                    raise CrxError(f"lien symbolique refusé : {path}")
                info = zipfile.ZipInfo(
                    os.path.relpath(path, folder).replace(os.sep, "/"),
                    FIXED_DATE)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                with open(path, "rb") as handle:
                    archive.writestr(info, handle.read())
    return buffer.getvalue()


def build(folder, key_path):
    """Renvoie (identifiant, contenu du fichier CRX)."""
    public = public_key(key_path)
    archive = zip_folder(folder)
    signed_data = _field(1, hashlib.sha256(public).digest()[:ID_BYTES])
    message = (SIGNATURE_CONTEXT + struct.pack("<I", len(signed_data))
               + signed_data + archive)
    signature = _openssl("dgst", "-sha256", "-sign", key_path, data=message)
    proof = _field(1, public) + _field(2, signature)
    header = (_field(FIELD_RSA_PROOF, proof)
              + _field(FIELD_SIGNED_DATA, signed_data))
    content = (MAGIC + struct.pack("<II", FORMAT_VERSION, len(header))
               + header + archive)
    return extension_id(public), content
