"""Finite local trial storage budgets, separate from protocol capacity.

The existing chain can outgrow the initial default. Desktop can suggest a
larger startup budget. Approval always binds the displayed budget.
Test scratch keeps its separate ArtifactBudget policy.
"""

DEFAULT_STORAGE_BYTES = 512 * 1024**2
MAX_STORAGE_BYTES = 2 * 1024**3
STORAGE_CHECK_ERRORS = frozenset({
    'GG_LOCAL_TESTNET_STORAGE_BUDGET', 'GG_LOCAL_TESTNET_DISK_SPACE',
    'GG_LOCAL_TESTNET_FILE_BUDGET', 'GG_LOCAL_TESTNET_STORAGE_LINK',
    'GG_LOCAL_TESTNET_STORAGE_TYPE',
})
