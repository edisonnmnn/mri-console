#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Simplified view_mags.py - Visualizes magnet positions without CadQuery dependency
For viewing passive shimming optimization results
"""
import sys
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import pandas as pd

# Only import magpylib for visualization (skip cadquery)
import magpylib as magpy
from scipy.spatial.transform import Rotation as R


def load_magnet_positions_simple(filename, mag_constant=[0, 1270, 0]):
    """Load magnet positions from Excel ledger file"""
    
    ledger = pd.read_excel(filename, 
              dtype={'X-pos': np.float64, 
                     'Y-pos': np.float64, 
                     'Z-pos': np.float64, 
                     'X-rot': np.float64, 
                     'Y-rot': np.float64,
                     'Z-rot': np.float64,
                     'Searched': np.float64,
                     'CostValue': np.float64,
                     'Used': np.float64,
                     'Placement_index': np.float64,
                     'Bmag': np.float64,
                     'Magnet_length': np.float64,
                     'Tag': str})   
    
    ledger.columns = ['X-pos','Y-pos','Z-pos','X-rot','Y-rot','Z-rot',
                      'Searched','CostValue','Used','Placement_index',
                      'Bmag','Magnet_length','Tag']
    
    mags = magpy.Collection(style_label='magnets')
    ledger = ledger.reset_index(drop=True)

    for idx_ledger, ledger_row in ledger.iterrows():
        mag_length = ledger.at[idx_ledger, 'Magnet_length']
        cube = magpy.magnet.Cuboid(
            magnetization=mag_constant, 
            dimension=(mag_length, mag_length, mag_length)
        )
        cube.position = (
            ledger.at[idx_ledger, 'X-pos'],
            ledger.at[idx_ledger, 'Y-pos'],
            ledger.at[idx_ledger, 'Z-pos']
        )
        cube.orientation = R.from_euler('zyx', [
            ledger.at[idx_ledger, 'Z-rot'],
            ledger.at[idx_ledger, 'Y-rot'],
            ledger.at[idx_ledger, 'X-rot']
        ], degrees=True)
        
        mags.add(cube)
           
    return ledger, mags


def plot_magnets_matplotlib(ledger, title="Shim Magnet Positions"):
    """Plot magnet positions using matplotlib (no VTK needed)"""
    
    fig = plt.figure(figsize=(12, 5))
    
    # 3D scatter plot
    ax1 = fig.add_subplot(121, projection='3d')
    ax1.scatter(
        ledger['X-pos'], 
        ledger['Y-pos'], 
        ledger['Z-pos'],
        c=ledger['Z-pos'],  # Color by Z position
        cmap='viridis',
        s=50
    )
    ax1.set_xlabel('X (mm)')
    ax1.set_ylabel('Y (mm)')
    ax1.set_zlabel('Z (mm)')
    ax1.set_title(f'{title}\n({len(ledger)} magnets)')
    
    # Top-down view (X-Y plane)
    ax2 = fig.add_subplot(122)
    scatter = ax2.scatter(
        ledger['X-pos'], 
        ledger['Y-pos'],
        c=ledger['Z-pos'],
        cmap='viridis',
        s=30
    )
    ax2.set_xlabel('X (mm)')
    ax2.set_ylabel('Y (mm)')
    ax2.set_title('Top-Down View (X-Y Plane)')
    ax2.set_aspect('equal')
    ax2.grid(True, alpha=0.3)
    plt.colorbar(scatter, ax=ax2, label='Z position (mm)')
    
    plt.tight_layout()
    plt.savefig('magnet_positions.png', dpi=150)
    plt.show()
    
    return fig


def define_sensor_points_on_sphere(num_pts, r, base_coord):
    """Define sensor points on a spherical shell (for field evaluation)"""
    indices = np.arange(0, num_pts, dtype=float) + 0.5
    
    phi = np.arccos(1 - 2*indices/num_pts)
    theta = np.pi * (1 + 5**0.5) * indices
    x = r * np.cos(theta) * np.sin(phi)
    y = r * np.sin(theta) * np.sin(phi)
    z = r * np.cos(phi)
    
    arr = np.stack((x, y, z), axis=1)
    arr = np.vstack([arr, np.array([0, 0, 0])])  # Add center point
    
    arr[:, 0] = arr[:, 0] + base_coord[0]
    arr[:, 1] = arr[:, 1] + base_coord[1]
    arr[:, 2] = arr[:, 2] + base_coord[2]

    sensor = magpy.Sensor(position=arr, style_size=2)
    return sensor


def calculate_homogeneity(B, component=0):
    """Calculate field homogeneity (ppm)"""
    Bcomp = B[:, component]
    meanfield = np.mean(Bcomp)
    eta = 1e6 * np.abs((np.max(Bcomp) - np.min(Bcomp)) / meanfield)
    return eta, meanfield


def main():
    # Configuration
    filename = 'passive_shim_eta_1279.9504.xlsx'  # Change this to your file
    mag_vect = [1270, 0, 0]  # Magnetization vector (mT) - X-directed
    
    print(f"Loading magnet positions from: {filename}")
    
    try:
        ledger, magnets = load_magnet_positions_simple(filename, mag_vect)
    except FileNotFoundError:
        print(f"ERROR: Could not find {filename}")
        print("Available .xlsx files in current directory:")
        import os
        for f in os.listdir('.'):
            if f.endswith('.xlsx'):
                print(f"  - {f}")
        return
    
    print(f"Loaded {len(ledger)} magnets")
    print(f"\nMagnet statistics:")
    print(f"  X range: {ledger['X-pos'].min():.1f} to {ledger['X-pos'].max():.1f} mm")
    print(f"  Y range: {ledger['Y-pos'].min():.1f} to {ledger['Y-pos'].max():.1f} mm")
    print(f"  Z range: {ledger['Z-pos'].min():.1f} to {ledger['Z-pos'].max():.1f} mm")
    print(f"  Magnet size: {ledger['Magnet_length'].iloc[0]:.1f} mm cubes")
    
    # Plot the magnets
    plot_magnets_matplotlib(ledger)
    
    # Calculate field at sensor points
    print("\nCalculating magnetic field...")
    col_sensors = magpy.Collection(style_label='sensors')
    sensor1 = define_sensor_points_on_sphere(20, 50, [0, 0, 0])  # 20 points, 50mm radius
    col_sensors.add(sensor1)
    
    B = col_sensors.getB(magnets)
    eta, meanB0 = calculate_homogeneity(B, component=0)  # X-component
    
    print(f"\nField results (shim magnets only):")
    print(f"  Mean B0: {meanB0:.4f} mT")
    print(f"  Homogeneity: {eta:.2f} ppm")
    
    # Try magpylib's built-in visualization
    print("\nAttempting magpylib 3D visualization...")
    try:
        magpy.show(magnets, col_sensors)
    except Exception as e:
        print(f"  magpylib.show() failed (VTK issue): {e}")
        print("  Using matplotlib visualization instead (saved as magnet_positions.png)")


if __name__ == "__main__":
    main()