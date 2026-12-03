#!/usr/bin/env python3
"""Entry point: python run.py <command> <core-folder>"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core_impact._deps import ensure  # noqa: E402

ensure(["pandas>=2.0", "openpyxl>=3.1", "requests>=2.28", "PyYAML>=6", "matplotlib>=3.7", "scikit-learn>=1.2", "python-pptx>=0.6.21"])
from core_impact.cli import main  # noqa: E402

sys.exit(main())
