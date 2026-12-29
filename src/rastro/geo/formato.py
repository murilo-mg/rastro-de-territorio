"""Contrato de serialização compartilhado entre o produtor e a verificação offline."""

import hashlib
import json

RADIOS = (250, 500, 1000, 2000, 3000)


def canonico(obj):
    return json.dumps(
        obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def identidade(obj):
    return hashlib.sha256(canonico(obj)).hexdigest()
