# SPDX-License-Identifier: Apache-2.0
# Copyright © 2026 Bijan Mousavi
# ruff: noqa: F401,F403

"""Compatibility facade for canonical fragment-ratio stability owners."""

from __future__ import annotations

from bijux_proteomics.io.chromatography.fragment_ratio_stability import *
from bijux_proteomics.io.raw.fragment_ratio_stability import (  # noqa: F401
    extract_mzml_dia_fragment_ratio_stability,
)
