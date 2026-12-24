#!/usr/bin/env python3
# Camaloop - one camera in, any camera out.
# Copyright (c) 2026 Khavish Auckaloo. MIT License; see LICENSE.

"""Start Camaloop from a checkout: python3 run.py"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from camaloop.app import main

if __name__ == "__main__":
    raise SystemExit(main())
