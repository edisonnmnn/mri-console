#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
passive_shim_test.py - Simplified passive shimming for testing/learning

This is a SIMPLIFIED version of Passive_shim_10_20_2023.py that:
1. Works with synthetic data (no .mat files needed)
2. Runs faster (fewer generations, smaller population)
3. Has extensive comments explaining what's happening
4. Can be used as a template for the real optimization

Run this to understand how the passive shimming optimization works!
"""

import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D
import pandas as pd
import warnings
warnings.filterwarnings("ignore")

# Magpylib for magnetic field simulation
import magpylib as magpy
from scipy.spatial.transform import Rotation as R

# Pymoo for genetic algorithm optimization
from pymoo.core.problem import ElementwiseProblem
from pymoo.core.variable import Choice, Binary
from pymoo.algorithms.moo.nsga2 import RankAndCrowdingSurvival
from pymoo.core.mixed import MixedVariableGA
from pymoo.optimize import minimize


# =============================================================================
# CONFIGURATION - Modify these for your setup!
# =============================================================================
CONFIG = {
    # Shim magnet properties
    'cube_side_length': 6.35,      # mm - size of cubic shim magnets
    'magnetization': [1270, 0, 0],  # mT - magnetization vector (N52 NdFeB ~ 1270 mT)
    
    # Shim ring geometry
    'rmin': 85.5,               # mm - radius where shim magnets are placed
    'mags_per_ring': 12,         # number of magnets around each ring (reduced for testing)
    
    # Z positions for shim rings (mm) - avoiding the center imaging region
    # For testing, use fewer rings
    'z_positions': np.concatenate([
        np.arange(-150, -50, 10),   # Rings on negative Z side
        np.arange(70, 155, 10)       # Rings on positive Z side
    ]),
    
    # Optimization settings (REDUCED for testing - increase for real runs)
    'population_size': 100,      # GA population (real: 100+)
    'num_generations': 75,      # GA generations (real: 1000-3000)
    
    # Sensor/DSV settings
    'num_sensor_points': 50,    # Points on measurement sphere
    'dsv_radius': 70,           # mm - radius of DSV for field evaluation
}


def create_synthetic_background_field(sensor_positions):
    """
    Create a synthetic B0 field with realistic inhomogeneity.
    
    In YOUR real project, this will be REPLACED with actual measured field data
    from map4_field.mat
    """
    num_points = len(sensor_positions)
    r = CONFIG['dsv_radius']
    
    # Main field: 50 mT in X direction
    B0 = 50.0
    
    # Add realistic inhomogeneity (simulating imperfect Halbach array)
    x, y, z = sensor_positions[:, 0], sensor_positions[:, 1], sensor_positions[:, 2]
    
    Bx = B0 + 0.15 * (z/r) + 0.08 * (x/r)**2 - 0.05 * (y/r)**2
    By = 0.02 * (x*y)/(r**2)
    Bz = 0.015 * (x*z)/(r**2)
    
    return np.column_stack([Bx, By, Bz])


def create_sensor_positions():
    """Create sensor positions on a spherical shell (Fibonacci sphere)"""
    num_pts = CONFIG['num_sensor_points']
    r = CONFIG['dsv_radius']
    
    indices = np.arange(0, num_pts, dtype=float) + 0.5
    phi = np.arccos(1 - 2*indices/num_pts)
    theta = np.pi * (1 + 5**0.5) * indices
    
    x = r * np.cos(theta) * np.sin(phi)
    y = r * np.sin(theta) * np.sin(phi)
    z = r * np.cos(phi)
    
    return np.column_stack([x, y, z])


def calculate_homogeneity_hz(B_field):
    """
    Calculate field homogeneity in Hz (for NMR/MRI).
    
    Homogeneity = 42580 * std(Bx)  [Hz]
    (42.58 MHz/T is the proton gyromagnetic ratio)
    """
    Bx = B_field[:, 0]
    # Remove mean to look at variations
    Bx_centered = Bx - np.mean(Bx)
    homogeneity_hz = 42580 * np.std(Bx_centered)  # Convert mT variation to Hz
    return homogeneity_hz


# =============================================================================
# GENETIC ALGORITHM OPTIMIZATION PROBLEM
# =============================================================================
class PassiveShimmingProblem(ElementwiseProblem):
    """
    Defines the optimization problem for passive shimming.
    
    Decision Variables:
    - Rotation angles for each magnet position (discrete: 0, 90, 180, 270 degrees)
    - Binary choice: place magnet or not at each position
    
    Objective:
    - Minimize field inhomogeneity (in Hz)
    """
    
    def __init__(self, **kwargs):
        # Store configuration
        self.cube_side = CONFIG['cube_side_length']
        self.mag_vec = CONFIG['magnetization']
        self.rmin = CONFIG['rmin']
        self.mags_per_ring = CONFIG['mags_per_ring']
        self.z_positions = CONFIG['z_positions']
        self.n_rings = len(self.z_positions)
        
        # Create sensor positions and background field
        self.sensor_positions = create_sensor_positions()
        self.B_background = create_synthetic_background_field(self.sensor_positions)
        
        # Calculate initial homogeneity
        initial_homogeneity = calculate_homogeneity_hz(self.B_background)
        print(f"Initial field homogeneity: {initial_homogeneity:.1f} Hz")
        print(f"  (Goal: reduce this as much as possible)")
        
        # Define optimization variables
        variables = dict()
        
        # Rotation for each position in a ring (applied to all rings)
        # Options: 0, 90, 180, 270 degrees
        for k in range(self.mags_per_ring):
            variables[f"rot_{k:02d}"] = Choice(options=[0, np.pi/2, np.pi, 3*np.pi/2])
        
        # Binary placement for each magnet position (ring × position)
        total_positions = self.mags_per_ring * self.n_rings
        for k in range(total_positions):
            variables[f"place_{k:03d}"] = Binary()
        
        print(f"\nOptimization variables:")
        print(f"  Rotation choices: {self.mags_per_ring}")
        print(f"  Binary placement decisions: {total_positions}")
        print(f"  Total: {self.mags_per_ring + total_positions} variables")
        
        super().__init__(vars=variables, n_obj=1, **kwargs)
    
    def _evaluate(self, x, out, *args, **kwargs):
        """
        Evaluate one candidate solution.
        
        This is called for each individual in the GA population.
        """
        # Extract rotation angles
        rotations = np.array([x[f"rot_{k:02d}"] for k in range(self.mags_per_ring)])
        
        # Extract binary placement decisions
        placements = np.array([x[f"place_{k:03d}"] 
                              for k in range(self.mags_per_ring * self.n_rings)])
        
        # Build magnet collection
        magnets = magpy.Collection(style_label='shims')
        
        # Angular positions around ring
        theta = np.linspace(0, 2*np.pi, self.mags_per_ring, endpoint=False)
        
        mag_count = 0
        placement_idx = 0
        
        for ring_idx, z_pos in enumerate(self.z_positions):
            for pos_idx in range(self.mags_per_ring):
                if placements[placement_idx]:  # If magnet should be placed here
                    # Calculate position
                    xx = self.rmin * np.cos(theta[pos_idx])
                    yy = self.rmin * np.sin(theta[pos_idx])
                    
                    # Create magnet
                    cube = magpy.magnet.Cuboid(
                        magnetization=self.mag_vec,
                        dimension=(self.cube_side, self.cube_side, self.cube_side)
                    )
                    cube.position = (xx, yy, z_pos)
                    
                    # Rotation: base angle + optimization variable
                    rot_z = np.degrees(theta[pos_idx] + rotations[pos_idx])
                    cube.orientation = R.from_euler('z', rot_z, degrees=True)
                    
                    magnets.add(cube)
                    mag_count += 1
                
                placement_idx += 1
        
        # Calculate total field (background + shim magnets)
        if mag_count == 0:
            # No magnets placed - return high cost
            out["F"] = 1e6
            return
        
        # Get field from shim magnets
        sensor = magpy.Sensor(position=self.sensor_positions)
        B_shim = sensor.getB(magnets)
        
        # Total field = background + shim correction
        # We want shim field to CANCEL inhomogeneities in background
        B_total = (self.B_background - np.mean(self.B_background, axis=0)) + B_shim
        
        # Calculate homogeneity (our objective to minimize)
        homogeneity = calculate_homogeneity_hz(B_total)
        
        out["F"] = homogeneity
    
    def get_solution_magnets(self, x):
        """Convert a solution to magnet collection and ledger for visualization."""
        rotations = np.array([x[f"rot_{k:02d}"] for k in range(self.mags_per_ring)])
        placements = np.array([x[f"place_{k:03d}"] 
                              for k in range(self.mags_per_ring * self.n_rings)])
        
        magnets = magpy.Collection(style_label='shims')
        theta = np.linspace(0, 2*np.pi, self.mags_per_ring, endpoint=False)
        
        ledger_data = []
        placement_idx = 0
        
        for ring_idx, z_pos in enumerate(self.z_positions):
            for pos_idx in range(self.mags_per_ring):
                if placements[placement_idx]:
                    xx = self.rmin * np.cos(theta[pos_idx])
                    yy = self.rmin * np.sin(theta[pos_idx])
                    rot_z = np.degrees(theta[pos_idx] + rotations[pos_idx])
                    
                    cube = magpy.magnet.Cuboid(
                        magnetization=self.mag_vec,
                        dimension=(self.cube_side, self.cube_side, self.cube_side)
                    )
                    cube.position = (xx, yy, z_pos)
                    cube.orientation = R.from_euler('z', rot_z, degrees=True)
                    magnets.add(cube)
                    
                    ledger_data.append({
                        'X-pos': xx, 'Y-pos': yy, 'Z-pos': z_pos,
                        'X-rot': 0, 'Y-rot': 0, 'Z-rot': rot_z,
                        'Searched': 0, 'CostValue': 0, 'Used': 1,
                        'Placement_index': placement_idx,
                        'Bmag': 0, 'Magnet_length': self.cube_side,
                        'Tag': f'ring_{ring_idx}'
                    })
                
                placement_idx += 1
        
        ledger = pd.DataFrame(ledger_data)
        return magnets, ledger


def run_optimization():
    """Run the passive shimming optimization."""
    
    print("="*70)
    print("PASSIVE SHIMMING OPTIMIZATION - TEST RUN")
    print("="*70)
    print(f"\nConfiguration:")
    print(f"  Shim magnet size: {CONFIG['cube_side_length']} mm cubes")
    print(f"  Shim ring radius: {CONFIG['rmin']} mm")
    print(f"  Magnets per ring: {CONFIG['mags_per_ring']}")
    print(f"  Number of rings: {len(CONFIG['z_positions'])}")
    print(f"  Z positions: {CONFIG['z_positions']}")
    print(f"  Population size: {CONFIG['population_size']}")
    print(f"  Generations: {CONFIG['num_generations']}")
    
    # Create problem
    problem = PassiveShimmingProblem()
    
    # Create algorithm
    algorithm = MixedVariableGA(
        pop_size=CONFIG['population_size'],
        survival=RankAndCrowdingSurvival()
    )
    
    # Run optimization
    print(f"\nStarting optimization...")
    print("(This may take a few minutes for the test, hours for real runs)")
    print("-"*70)
    
    result = minimize(
        problem,
        algorithm,
        ('n_gen', CONFIG['num_generations']),
        verbose=True
    )
    
    print("-"*70)
    print(f"\nOptimization complete!")
    print(f"  Best homogeneity achieved: {result.F[0]:.1f} Hz")
    
    # Get the best solution
    best_x = result.X
    magnets, ledger = problem.get_solution_magnets(best_x)
    
    print(f"  Number of shim magnets used: {len(ledger)}")
    
    # Calculate final field
    sensor = magpy.Sensor(position=problem.sensor_positions)
    B_shim = sensor.getB(magnets)
    B_total = (problem.B_background - np.mean(problem.B_background, axis=0)) + B_shim
    
    # Compare before and after
    initial_homog = calculate_homogeneity_hz(problem.B_background)
    final_homog = calculate_homogeneity_hz(B_total)
    improvement = (initial_homog - final_homog) / initial_homog * 100
    
    print(f"\n  Improvement:")
    print(f"    Before shimming: {initial_homog:.1f} Hz")
    print(f"    After shimming:  {final_homog:.1f} Hz")
    print(f"    Reduction: {improvement:.1f}%")
    
    return result, problem, magnets, ledger


def visualize_results(problem, magnets, ledger):
    """Visualize the optimization results."""
    
    fig = plt.figure(figsize=(15, 10))
    
    # 1. 3D view of shim magnets
    ax1 = fig.add_subplot(221, projection='3d')
    if len(ledger) > 0:
        ax1.scatter(
            ledger['X-pos'], ledger['Y-pos'], ledger['Z-pos'],
            c=ledger['Z-pos'], cmap='viridis', s=50
        )
    ax1.set_xlabel('X (mm)')
    ax1.set_ylabel('Y (mm)')
    ax1.set_zlabel('Z (mm)')
    ax1.set_title(f'Shim Magnet Positions\n({len(ledger)} magnets)')
    
    # 2. Top-down view
    ax2 = fig.add_subplot(222)
    if len(ledger) > 0:
        scatter = ax2.scatter(
            ledger['X-pos'], ledger['Y-pos'],
            c=ledger['Z-pos'], cmap='viridis', s=30
        )
        plt.colorbar(scatter, ax=ax2, label='Z (mm)')
    
    # Draw ring circle
    theta = np.linspace(0, 2*np.pi, 100)
    ax2.plot(CONFIG['rmin']*np.cos(theta), CONFIG['rmin']*np.sin(theta), 
             'r--', alpha=0.5, label=f"r={CONFIG['rmin']}mm")
    ax2.set_xlabel('X (mm)')
    ax2.set_ylabel('Y (mm)')
    ax2.set_title('Top-Down View')
    ax2.set_aspect('equal')
    ax2.legend()
    ax2.grid(True, alpha=0.3)
    
    # 3. Field comparison
    ax3 = fig.add_subplot(223)
    
    # Get fields
    sensor = magpy.Sensor(position=problem.sensor_positions)
    B_shim = sensor.getB(magnets) if len(ledger) > 0 else np.zeros_like(problem.B_background)
    B_before = problem.B_background[:, 0]
    B_after = (problem.B_background[:, 0] - np.mean(problem.B_background[:, 0])) + B_shim[:, 0]
    
    x_vals = range(len(B_before))
    ax3.plot(x_vals, B_before - np.mean(B_before), 'b-o', label='Before shimming', alpha=0.7)
    ax3.plot(x_vals, B_after, 'g-s', label='After shimming', alpha=0.7)
    ax3.axhline(y=0, color='k', linestyle='--', alpha=0.3)
    ax3.set_xlabel('Sensor Index')
    ax3.set_ylabel('Bx - mean (mT)')
    ax3.set_title('Field Variation at Sensors')
    ax3.legend()
    ax3.grid(True, alpha=0.3)
    
    # 4. Histogram comparison
    ax4 = fig.add_subplot(224)
    ax4.hist(B_before - np.mean(B_before), bins=15, alpha=0.5, label='Before', color='blue')
    ax4.hist(B_after, bins=15, alpha=0.5, label='After', color='green')
    ax4.set_xlabel('Bx deviation (mT)')
    ax4.set_ylabel('Count')
    ax4.set_title('Field Distribution')
    ax4.legend()
    
    plt.tight_layout()
    plt.savefig('passive_shimming_results.png', dpi=150)
    print(f"\nResults saved to: passive_shimming_results.png")
    plt.show()


def save_results(ledger, homogeneity):
    """Save optimization results to Excel file."""
    filename = f'passive_shim_test_eta_{homogeneity:.1f}.xlsx'
    ledger.to_excel(filename, index=False)
    print(f"Ledger saved to: {filename}")
    return filename


def main():
    """Main function to run the test."""
    
    # Run optimization
    result, problem, magnets, ledger = run_optimization()
    
    # Visualize
    visualize_results(problem, magnets, ledger)
    
    # Save
    if len(ledger) > 0:
        save_results(ledger, result.F[0])
    
    print("\n" + "="*70)
    print("TEST COMPLETE!")
    print("="*70)
    print("""
Next steps for your REAL project:
1. Wait for field maps (in ~3.5 days)
2. Replace the synthetic data with your measured field data
3. Adjust CONFIG parameters for your actual scanner geometry
4. Run with more generations (1000-3000) for better results
5. Export to CAD using magcadexporter.py
""")
    
    return result, problem, magnets, ledger


if __name__ == "__main__":
    result, problem, magnets, ledger = main()