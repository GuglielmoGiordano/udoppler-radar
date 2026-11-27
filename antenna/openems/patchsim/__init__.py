"""patchsim — small openEMS toolkit for the 24 GHz radar antenna.

geometry.py : Substrate, CPPatch (pure geometry, no solver needed)
model.py    : SimSettings, PatchModel (build / run openEMS, return result objects)
feed.py     : MicrostripFeed + microstrip synthesis (Hammerstad-Jensen)
msl_model.py: EdgeFedPatchModel (patch fed by a real microstrip line)
tjunction.py: TJunction, TJunctionModel (3-port corporate-feed T, S-parameters)
sr_subarray.py: SRSubArray (2x2 sequential-rotation layout, phase solver, DRC)
results.py  : S11Result, AxialRatioResult, PatternResult (plots + summaries)
"""
from .geometry import Substrate, CPPatch, graded_lines
from .results import (S11Result, AxialRatioResult, PatternResult,
                      axial_ratio_db, circular_components, band_edges)
from .model import SimSettings, PatchModel
from .feed import MicrostripFeed, msl_width, msl_z0, msl_eps_eff, msl_quarter_wave
from .msl_model import EdgeFedPatchModel
from .tjunction import TJunction, TJunctionModel, TJunctionResult
from .sr_subarray import SRSubArray, check_sr_phasing

__all__ = ['SRSubArray', 'check_sr_phasing', 'TJunction', 'TJunctionModel', 'TJunctionResult', 'MicrostripFeed', 'EdgeFedPatchModel', 'msl_width', 'msl_z0',
           'msl_eps_eff', 'msl_quarter_wave', 'Substrate', 'CPPatch', 'graded_lines', 'SimSettings', 'PatchModel',
           'S11Result', 'AxialRatioResult', 'PatternResult',
           'axial_ratio_db', 'circular_components', 'band_edges']
