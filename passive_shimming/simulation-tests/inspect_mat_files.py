#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
inspect_mat_files.py - Understand what's in the input .mat files

This script helps you understand what data you need to provide for passive shimming.

For YOUR real project, you'll need to replace map4_field.mat and map4_pos.mat
with YOUR measured field data from the MRI scanner.
"""

import numpy as np
import scipy.io as sio
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D


def inspect_mat_file(filename):
    """Load and describe contents of a .mat file"""
    print(f"\n{'='*60}")
    print(f"Inspecting: {filename}")
    print('='*60)
    
    try:
        data = sio.loadmat(filename)
    except FileNotFoundError:
        print(f"  ERROR: File not found!")
        return None
    
    # Filter out metadata keys (start with __)
    keys = [k for k in data.keys() if not k.startswith('__')]
    
    print(f"Variables in file: {keys}")
    
    for key in keys:
        arr = data[key]
        print(f"\n  '{key}':")
        print(f"    Shape: {arr.shape}")
        print(f"    Dtype: {arr.dtype}")
        print(f"    Min: {np.min(arr):.6f}")
        print(f"    Max: {np.max(arr):.6f}")
        print(f"    Mean: {np.mean(arr):.6f}")
        if arr.ndim == 2 and arr.shape[1] >= 3:
            print(f"    First 3 rows:\n{arr[:3, :]}")
    
    return data


def explain_data_format():
    """Explain what data format is expected"""
    
    explanation = """
╔══════════════════════════════════════════════════════════════════════════════╗
║                    UNDERSTANDING THE INPUT DATA FILES                        ║
╠══════════════════════════════════════════════════════════════════════════════╣
║                                                                              ║
║  For passive shimming, you need TWO pieces of information:                   ║
║                                                                              ║
║  1. map4_pos.mat (SENSOR POSITIONS)                                          ║
║     ─────────────────────────────────                                        ║
║     • Contains: 'pos' - an Nx3 matrix of [X, Y, Z] coordinates               ║
║     • Units: millimeters (mm)                                                ║
║     • These are the locations where you MEASURED the magnetic field          ║
║     • Typically distributed over a sphere (DSV - Diameter Spherical Volume)  ║
║     • Example: 21 points on a 100mm diameter sphere for head imaging         ║
║                                                                              ║
║  2. map4_field.mat (MEASURED B-FIELD)                                        ║
║     ─────────────────────────────────                                        ║
║     • Contains: 'field_matrix' - an Nx3 matrix of [Bx, By, Bz] values        ║
║     • Units: milliTesla (mT)                                                 ║
║     • Each row corresponds to the same row in the position file              ║
║     • This is the ACTUAL measured field from your MRI scanner                ║
║     • The optimization tries to CORRECT inhomogeneities in this field        ║
║                                                                              ║
║  HOW TO GET YOUR OWN DATA:                                                   ║
║  ─────────────────────────                                                   ║
║  Personal "field maps"                                                       ║
║                                                                              ║
║  Typical workflow:                                                           ║
║  1. Place a field mapping probe/phantom in the scanner                       ║
║  2. Measure B-field at multiple known positions (usually automated)          ║
║  3. Export positions and field values to .mat files                          ║
║  4. Run this passive shimming optimization                                   ║
║  5. The output tells you where to place shim magnets                         ║
║                                                                              ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""
    print(explanation)


def create_synthetic_test_data():
    """
    Create synthetic test data for testing the passive shimming code
    WITHOUT needing real MRI field measurements.
    
    This simulates a typical scenario:
    - Main B0 field of ~50 mT (typical for portable MRI)
    - Some inhomogeneity (realistic imperfection)
    """
    
    print("\n" + "="*60)
    print("CREATING SYNTHETIC TEST DATA")
    print("="*60)
    
    # Define sensor positions on a spherical shell
    # Using Fibonacci sphere for even distribution
    num_points = 21
    r = 50  # mm - radius of measurement sphere (DSV/2)
    
    indices = np.arange(0, num_points, dtype=float) + 0.5
    phi = np.arccos(1 - 2*indices/num_points)
    theta = np.pi * (1 + 5**0.5) * indices
    
    x = r * np.cos(theta) * np.sin(phi)
    y = r * np.sin(theta) * np.sin(phi)
    z = r * np.cos(phi)
    
    # Add center point
    x = np.append(x, 0)
    y = np.append(y, 0)
    z = np.append(z, 0)
    
    positions = np.column_stack([x, y, z])
    
    # Create synthetic B-field with realistic inhomogeneity
    # Main field: 50 mT in X direction (typical for Halbach array)
    B0 = 50.0  # mT
    
    # Add some realistic inhomogeneity patterns
    # Linear gradients + quadratic terms (spherical harmonics approximation)
    Bx = B0 + 0.1 * (z/r) + 0.05 * (x/r)**2 - 0.03 * (y/r)**2  # Main component with inhomogeneity
    By = 0.02 * (x*y)/(r**2)  # Small cross-terms
    Bz = 0.01 * (x*z)/(r**2)  # Small cross-terms
    
    field_matrix = np.column_stack([Bx, By, Bz])
    
    # Calculate initial homogeneity
    meanB = np.mean(Bx)
    inhomogeneity_ppm = 1e6 * (np.max(Bx) - np.min(Bx)) / meanB
    
    print(f"\nSynthetic data created:")
    print(f"  Number of sensor points: {len(positions)}")
    print(f"  Measurement sphere radius: {r} mm (DSV = {2*r} mm)")
    print(f"  Mean B0 field: {meanB:.4f} mT")
    print(f"  Initial inhomogeneity: {inhomogeneity_ppm:.1f} ppm")
    print(f"  (This is what the passive shimming will try to reduce)")
    
    # Save to .mat files
    sio.savemat('synthetic_pos.mat', {'pos': positions})
    sio.savemat('synthetic_field.mat', {'field_matrix': field_matrix})
    
    print(f"\nSaved: synthetic_pos.mat")
    print(f"Saved: synthetic_field.mat")
    
    # Visualize
    fig = plt.figure(figsize=(14, 5))
    
    # Plot sensor positions
    ax1 = fig.add_subplot(131, projection='3d')
    ax1.scatter(x, y, z, c=Bx, cmap='RdBu_r', s=50)
    ax1.set_xlabel('X (mm)')
    ax1.set_ylabel('Y (mm)')
    ax1.set_zlabel('Z (mm)')
    ax1.set_title(f'Sensor Positions\n({len(x)} points)')
    
    # Plot field strength
    ax2 = fig.add_subplot(132)
    ax2.scatter(range(len(Bx)), Bx, c='blue', s=30)
    ax2.axhline(y=meanB, color='r', linestyle='--', label=f'Mean = {meanB:.3f} mT')
    ax2.set_xlabel('Sensor Index')
    ax2.set_ylabel('Bx (mT)')
    ax2.set_title(f'Field at Each Sensor\nHomogeneity: {inhomogeneity_ppm:.0f} ppm')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    # Plot field distribution
    ax3 = fig.add_subplot(133)
    ax3.hist(Bx, bins=15, edgecolor='black', alpha=0.7)
    ax3.axvline(x=meanB, color='r', linestyle='--', label=f'Mean = {meanB:.3f} mT')
    ax3.set_xlabel('Bx (mT)')
    ax3.set_ylabel('Count')
    ax3.set_title('Field Distribution')
    ax3.legend()
    
    plt.tight_layout()
    plt.savefig('synthetic_data_visualization.png', dpi=150)
    plt.show()
    
    return positions, field_matrix


def main():
    explain_data_format()
    
    # Try to inspect real files if they exist
    print("\n" + "="*60)
    print("ATTEMPTING TO INSPECT EXISTING .MAT FILES")
    print("="*60)
    
    pos_data = inspect_mat_file('map4_pos.mat')
    field_data = inspect_mat_file('map4_field.mat')
    
    if pos_data is None or field_data is None:
        print("\n⚠️  Real .mat files not found in current directory.")
        print("    Creating synthetic test data instead...")
        create_synthetic_test_data()
    else:
        print("\n✓ Real data files found and inspected!")
        
        # Visualize the real data
        pos = pos_data['pos']
        field = field_data['field_matrix']
        
        Bx = field[:, 0]
        meanB = np.mean(Bx)
        inhomogeneity = 1e6 * (np.max(Bx) - np.min(Bx)) / meanB
        
        print(f"\nYour current field data:")
        print(f"  Mean B0: {meanB:.4f} mT ({meanB*42.58:.2f} MHz proton frequency)")
        print(f"  Inhomogeneity: {inhomogeneity:.1f} ppm")
        print(f"  → Passive shimming will try to reduce this!")


if __name__ == "__main__":
    main()