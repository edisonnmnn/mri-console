# -*- coding: utf-8 -*-
"""
Created on Fri Jul 28 19:01:59 2023

@author: la506
"""

import cadquery as cq
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt

# takes the name of the excel ledger filename and the CAD template filename. It is important that the center of mass of the CAD object is centered at 0!

def export_magnet_ledger_to_cad(xlsfilename,templatefile):
    assy = cq.Assembly()
    
    
    ledger = pd.read_excel(xlsfilename, 
               dtype={'X-pos': float, 
                      'Y-pos': float, 
                      'Z-pos': float, 
                      'X-rot': float, 
                      'Y-rot': float,
                      'Z-rot': float,
                      'Searched': float,
                      'CostValue': float,
                      'Used': float,
                      'Placement_index': float,
                      'Bmag': float,
                      'Magnet_length': float,
                      'Tag': str})   
    
    ledger.columns = ['X-pos','Y-pos','Z-pos','X-rot','Y-rot','Z-rot','Searched','CostValue','Used','Placement_index','Bmag','Magnet_length','Tag']
    ledger = ledger.reset_index(drop=True) #needed correction since rows are dropped

    for idx_ledger, ledger_row in ledger.iterrows():
        print('iterating index: ' + str(idx_ledger) + ' out of: ' + str(ledger.shape[0]))
        # cube_w_margine = (ledger_row['Magnet_length'],
                          # ledger_row['Magnet_length'],
                          # ledger_row['Magnet_length'])
        # if(idx_ledger==0):
            # result = cq.Workplane("YZ").box(cube_w_margine[0], cube_w_margine[1], cube_w_margine[2]).circle(0.5).extrude(cube_w_margine[0]/2+1).rotateAboutCenter((1, 0, 0), ledger_row['X-rot']).rotateAboutCenter((0, 1, 0), ledger_row['Y-rot']).rotateAboutCenter((0, 0, 1), ledger_row['Z-rot']).translate((ledger_row['X-pos'],ledger_row['Y-pos'],ledger_row['Z-pos']))

# rotating in the Z, Y, and X directions in this order. doing this at the center and then translating to a position


# LA commented out 9.20.23---------------------------
        # result = cq.Workplane("YZ").box(cube_w_margine[0], cube_w_margine[1], cube_w_margine[2]).circle(0.5).extrude(cube_w_margine[0]/2+1).rotateAboutCenter((0, 0, 1), ledger_row['Z-rot']).rotateAboutCenter((0, 1, 0), ledger_row['Y-rot']).rotateAboutCenter((1, 0, 0), ledger_row['X-rot']).translate((ledger_row['X-pos'],ledger_row['Y-pos'],ledger_row['Z-pos']))
        
        result = cq.importers.importStep(templatefile).rotateAboutCenter((0, 0, 1), ledger_row['Z-rot']).rotateAboutCenter((0, 1, 0), ledger_row['Y-rot']).rotateAboutCenter((1, 0, 0), ledger_row['X-rot']).translate((ledger_row['X-pos'],ledger_row['Y-pos'],ledger_row['Z-pos']))
        # else:
            # result2 = cq.Workplane("YZ").box(cube_w_margine[0], cube_w_margine[1], cube_w_margine[2]).circle(0.5).extrude(cube_w_margine[0]/2+1).rotateAboutCenter((1, 0, 0), ledger_row['X-rot']).rotateAboutCenter((0, 1, 0), ledger_row['Y-rot']).rotateAboutCenter((0, 0, 1), ledger_row['Z-rot']).translate((ledger_row['X-pos'],ledger_row['Y-pos'],ledger_row['Z-pos']))
            # result = result.union(result2)
            
        
        # cq.exporters.export(result, filename[:-4]+ 'step')
        assy.add(result,color=cq.Color("red"))

    assy.save(xlsfilename[:-4]+ 'step')


def export_printable_shim_tray(xlsfilename, templatefile, inner_radius, wall_thickness, length,
                                pocket_clearance=0.15, chunk_z_range=None):
    # Single-body printable tray: hollow cylinder with magnet-shaped pockets cut at each
    # ledger position. Outputs one STEP solid (no floating bodies), suitable for slicing.
    #
    # pocket_clearance: extra mm added on each side of the magnet cutter to absorb FDM tolerance.
    #                   Tune by printing a test chunk; typical PLA values 0.1-0.2 mm.
    # chunk_z_range: (z_min, z_max) — only cuts pockets for magnets whose Z-pos is in range,
    #                and shortens the tray to span just that slice. Use for test prints.

    ledger = pd.read_excel(xlsfilename,
               dtype={'X-pos': float, 'Y-pos': float, 'Z-pos': float,
                      'X-rot': float, 'Y-rot': float, 'Z-rot': float,
                      'Magnet_length': float})

    if chunk_z_range is not None:
        z_min, z_max = chunk_z_range
        ledger = ledger[(ledger['Z-pos'] >= z_min) & (ledger['Z-pos'] <= z_max)].reset_index(drop=True)
        length = (z_max - z_min) + 10
        tray_z_center = (z_min + z_max) / 2.0
    else:
        tray_z_center = 0.0

    print(f'Building tray (length={length:.1f}mm, {len(ledger)} pockets)')

    tray = (cq.Workplane("XY")
        .cylinder(length, inner_radius + wall_thickness)
        .cut(cq.Workplane("XY").cylinder(length, inner_radius))
        .translate((0, 0, tray_z_center)))

    for idx, row in ledger.iterrows():
        if idx % 10 == 0:
            print(f'  cutting pocket {idx}/{len(ledger)}')
        cutter_size = row['Magnet_length'] + 2 * pocket_clearance
        pocket = (cq.Workplane("XY")
            .box(cutter_size, cutter_size, cutter_size)
            .rotateAboutCenter((0, 0, 1), row['Z-rot'])
            .rotateAboutCenter((0, 1, 0), row['Y-rot'])
            .rotateAboutCenter((1, 0, 0), row['X-rot'])
            .translate((row['X-pos'], row['Y-pos'], row['Z-pos'])))
        tray = tray.cut(pocket)

    suffix = '_test_chunk.step' if chunk_z_range is not None else '_printable_tray.step'
    out_path = xlsfilename[:-5] + suffix
    cq.exporters.export(tray, out_path)
    print(f'Saved: {out_path}')
    return out_path


def export_dual_ring_trays(xlsfilename, inner_radius=65, wall_thickness=1.7,
                            rail_outer_radius=71.5, rail_width=6.0,
                            cluster_margin=3.0, pocket_clearance=0.15):
    # Two separate ring trays (front + rear), matching the final_assembly2 OBJ design:
    # thin hollow wall + vertical rails at each magnet angular position + pockets cut in.
    # Auto-splits the ledger into two clusters by detecting the largest Z-gap.
    # Outputs two STEP files; print them as two separate parts.

    ledger = pd.read_excel(xlsfilename,
               dtype={'X-pos': float, 'Y-pos': float, 'Z-pos': float,
                      'X-rot': float, 'Y-rot': float, 'Z-rot': float,
                      'Magnet_length': float})

    # Split into two Z clusters by the biggest gap
    z_sorted = sorted(ledger['Z-pos'].tolist())
    gaps = [(z_sorted[i+1] - z_sorted[i], i) for i in range(len(z_sorted)-1)]
    biggest = max(gaps, key=lambda g: g[0])
    split_z = (z_sorted[biggest[1]] + z_sorted[biggest[1]+1]) / 2.0
    print(f'Splitting at Z={split_z:.2f} (gap of {biggest[0]:.2f}mm)')

    # Angular positions of rails = unique magnet angles in the ledger
    thetas_rad = np.arctan2(ledger['Y-pos'], ledger['X-pos'])
    rail_thetas_deg = sorted({round(np.degrees(t), 1) for t in thetas_rad})
    print(f'Rail angles: {rail_thetas_deg}')

    rail_radial_thickness = rail_outer_radius - inner_radius  # rail spans full wall + extension
    rail_center_radius = (inner_radius + rail_outer_radius) / 2.0
    outer_wall_radius = inner_radius + wall_thickness

    out_paths = []
    for label, sub in [('rear', ledger[ledger['Z-pos'] < split_z]),
                       ('front', ledger[ledger['Z-pos'] >= split_z])]:
        sub = sub.reset_index(drop=True)
        z_min = sub['Z-pos'].min() - cluster_margin
        z_max = sub['Z-pos'].max() + cluster_margin
        height = z_max - z_min
        z_center = (z_min + z_max) / 2.0
        print(f'\n[{label}] {len(sub)} magnets, Z=[{z_min:.1f}, {z_max:.1f}], height={height:.1f}mm')

        # Thin hollow cylinder wall
        ring = (cq.Workplane("XY")
            .cylinder(height, outer_wall_radius)
            .cut(cq.Workplane("XY").cylinder(height, inner_radius))
            .translate((0, 0, z_center)))

        # Add vertical rails at each magnet angular position
        for theta in rail_thetas_deg:
            rail = (cq.Workplane("XY")
                .box(rail_radial_thickness, rail_width, height)
                .translate((rail_center_radius, 0, z_center))
                .rotate((0, 0, 0), (0, 0, 1), theta))
            ring = ring.union(rail)

        # Cut magnet pockets
        for idx, row in sub.iterrows():
            if idx % 10 == 0:
                print(f'  cutting pocket {idx}/{len(sub)}')
            cutter_size = row['Magnet_length'] + 2 * pocket_clearance
            # Cutter is long enough radially to clear through both wall and rail
            pocket = (cq.Workplane("XY")
                .box(cutter_size, cutter_size, cutter_size)
                .rotateAboutCenter((0, 0, 1), row['Z-rot'])
                .rotateAboutCenter((0, 1, 0), row['Y-rot'])
                .rotateAboutCenter((1, 0, 0), row['X-rot'])
                .translate((row['X-pos'], row['Y-pos'], row['Z-pos'])))
            ring = ring.cut(pocket)

        out_path = xlsfilename[:-5] + f'_{label}_tray.step'
        cq.exporters.export(ring, out_path)
        print(f'Saved: {out_path}')
        out_paths.append(out_path)

    return out_paths
