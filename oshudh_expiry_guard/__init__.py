# SPDX-License-Identifier: MIT
"""Oshudh Expiry Guard — batch expiry and FEFO audit for pharmacies."""
from .core import Batch, Policy, action_drafts, audit, parse_date, read_batches, summarize

__version__ = "0.1.0"
__all__ = ["Batch", "Policy", "action_drafts", "audit", "parse_date",
           "read_batches", "summarize", "__version__"]
