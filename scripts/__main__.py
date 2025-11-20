"""
Entry point for running scripts as a module.

Usage: python -m scripts.generate_data
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

# Import and run the generate_data script
from scripts.generate_data import generate_all_data
import asyncio

if __name__ == "__main__":
    asyncio.run(generate_all_data())
