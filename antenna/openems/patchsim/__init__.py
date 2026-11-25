"""patchsim — small openEMS toolkit for the 24 GHz radar antenna.

geometry.py : Substrate, CPPatch (pure geometry, no solver needed)
model.py    : SimSettings, PatchModel (build / run openEMS, return result objects)
results.py  : S11Result, AxialRatioResult, PatternResult (plots + summaries)
"""
from .geometry import Substrate, CPPatch, graded_lines
from .results import (S11Result, AxialRatioResult, PatternResult,
                      axial_ratio_db, circular_components, band_edges)
from .model import SimSettings, PatchModel

__all__ = ['Substrate', 'CPPatch', 'graded_lines', 'SimSettings', 'PatchModel',
           'S11Result', 'AxialRatioResult', 'PatternResult',
           'axial_ratio_db', 'circular_components', 'band_edges']
