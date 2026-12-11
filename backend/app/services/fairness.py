"""Provably fair results, owned by Chat 1.

At round start the server makes a random seed and publishes only sha256(seed). After the round it reveals the seed,
so anyone can check both:
    sha256(serverSeed)                              == seedHash
    int(HMAC_SHA256(key=serverSeed, msg=f"{room}:{period}"), 16) % 10 == result
(seed and message are used as UTF-8 text; the hex digest is read as one big number.)
"""

import hashlib
import hmac
import secrets


def new_seed() -> str:
    return secrets.token_hex(32)


def seed_hash(seed: str) -> str:
    return hashlib.sha256(seed.encode()).hexdigest()


def result_for(seed: str, room: str, period: str) -> int:
    digest = hmac.new(seed.encode(), f"{room}:{period}".encode(), hashlib.sha256).hexdigest()
    return int(digest, 16) % 10
