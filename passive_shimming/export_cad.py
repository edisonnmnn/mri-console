# TESTING magcadexporter (edison)
# export_magnet_ledger_to_cad(xlsfilename,templatefile):

import os
import magcadexporter
import magcadexporterTEST
import pandas as pd

_dir = os.path.dirname(os.path.abspath(__file__))
templatefile = os.path.join(_dir, 'template_3mm_magnet_v1.step')
filename = os.path.join(_dir, 'passive_shim_eta_1279.9504.xlsx')

# Two separate ring trays (front + rear) with rails + magnet pockets.
# Matches the final_assembly2 OBJ design. Print front and rear as two parts.
magcadexporter.export_dual_ring_trays(
    filename,
    inner_radius=65,
    wall_thickness=1.7,
    rail_outer_radius=71.5,
    rail_width=6.0,
    cluster_margin=3.0,
    pocket_clearance=0.15,
)