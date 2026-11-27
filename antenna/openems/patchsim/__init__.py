"""patchsim — small openEMS toolkit for the 24 GHz radar antenna.

geometry.py : Substrate, CPPatch (pure geometry, no solver needed)
model.py    : SimSettings, PatchModel (build / run openEMS, return result objects)
feed.py     : MicrostripFeed + microstrip synthesis (Hammerstad-Jensen)
msl_model.py: EdgeFedPatchModel (patch fed by a real microstrip line)
tjunction.py: TJunction, TJunctionModel (3-port corporate-feed T, S-parameters)
sr_subarray.py: SRSubArray (2x2 sequential-rotation layout, phase solver, DRC)
sr_model.py : SRSubArrayModel (full-wave openEMS model of that 2x2 layout)
ring_subarray.py: RingSRSubArray (same 2x2, series-ring feed), ring_impedances
ring_array4x4.py: RingArray4x4 (4 ring-fed 2x2s + central ring, 2-level SR)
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
from .sr_model import SRSubArrayModel
from .ring_subarray import RingSRSubArray, ring_impedances
from .ring_array4x4 import RingArray4x4

__all__ = ['RingArray4x4', 'RingSRSubArray', 'ring_impedances', 'SRSubArrayModel', 'SRSubArray', 'check_sr_phasing', 'TJunction', 'TJunctionModel', 'TJunctionResult', 'MicrostripFeed', 'EdgeFedPatchModel', 'msl_width', 'msl_z0',
           'msl_eps_eff', 'msl_quarter_wave', 'Substrate', 'CPPatch', 'graded_lines', 'SimSettings', 'PatchModel',
           'S11Result', 'AxialRatioResult', 'PatternResult',
           'axial_ratio_db', 'circular_components', 'band_edges']
