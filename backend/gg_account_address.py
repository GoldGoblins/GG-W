"""Human aliases for native DAGoblin accounts; wire identities stay canonical.

A human address is ``0x`` followed by the complete 32-byte Ed25519 public key.
It is not an EVM address. Do not use these helpers to relax signed documents,
genesis, profile storage, proof responses or the native account validator.
"""
from __future__ import annotations


def parse_address(value):
    """Accept a human alias or the legacy raw key at an unsigned input boundary."""
    from backend.gg_financial_dag import account_address
    if type(value) is str and value.startswith('0x'):
        value = value[2:]
    return account_address(value)


def format_address(raw):
    """Format a validated canonical key without shortening or changing its bytes."""
    from backend.gg_financial_dag import account_address
    return '0x' + account_address(raw)
