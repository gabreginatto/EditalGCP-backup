#!/usr/bin/env python3
"""
Data models for the EditalAnalyzer system.

This module contains shared dataclasses used across different analyzer components.
"""

from dataclasses import dataclass
from typing import List, Optional


@dataclass
class ProcessoItem:
    """Represents a single item in a procurement process"""
    item_number: str
    description: str
    quantity: str
    unit: str
    estimated_value: Optional[str] = None
    specifications: Optional[str] = None


@dataclass
class ProcessoLote:
    """Represents a lot/group in a procurement process"""
    lote_number: str
    description: str
    items: List[ProcessoItem]
    total_value: Optional[str] = None


@dataclass
class ProcessoReport:
    """Structured report for a procurement process"""
    processo_id: str
    city: str
    organization: str
    object_description: str
    opening_date: Optional[str] = None
    proposal_deadline: Optional[str] = None
    estimated_total_value: Optional[str] = None
    lotes: List[ProcessoLote] = None
    
    def __post_init__(self):
        if self.lotes is None:
            self.lotes = []