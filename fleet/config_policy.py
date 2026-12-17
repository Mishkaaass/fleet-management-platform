"""Bounded, locally defined HTTP service settings; no remote file paths or shell."""
import hashlib
import json

PROFILES = {
    'standard': {'read_timeout_ms': 2000, 'write_timeout_ms': 2000, 'max_header_bytes': 4096},
    'responsive': {'read_timeout_ms': 1000, 'write_timeout_ms': 1000, 'max_header_bytes': 2048},
    'conservative': {'read_timeout_ms': 4000, 'write_timeout_ms': 4000, 'max_header_bytes': 8192},
}


def config_proof(profile):
    data = {'profile': profile, **PROFILES[profile]}
    return {**data, 'sha256': hashlib.sha256(json.dumps(data, sort_keys=True, separators=(',', ':')).encode()).hexdigest(), 'healthy': True}


def valid_config(result, expected=None):
    profile = result.get('profile')
    return isinstance(profile, str) and profile in PROFILES and (expected is None or profile == expected) and result == config_proof(profile)
