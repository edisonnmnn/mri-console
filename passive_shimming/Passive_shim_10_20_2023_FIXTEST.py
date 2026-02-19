#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''
Passive shimming - 20cm - 10/18/2023
FIXED for pymoo 0.6.x compatibility
'''

import sys
sys.path.append("..")

# Check if running as main script or being imported
import os

import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import pickle
import warnings
warnings.filterwarnings("ignore")

# Magpylib imports
import magpylib as magpy
from magpylib.magnet import Cuboid, CylinderSegment
from scipy.spatial.transform import Rotation as R

# Pymoo imports - FIXED for 0.6.x
from pymoo.core.problem import ElementwiseProblem
from pymoo.algorithms.soo.nonconvex.ga import GA
from pymoo.algorithms.moo.nsga2 import NSGA2, RankAndCrowdingSurvival
from pymoo.core.mixed import MixedVariableGA, MixedVariableMating, MixedVariableSampling, MixedVariableDuplicateElimination
from pymoo.core.variable import Real, Integer, Choice, Binary
from pymoo.optimize import minimize
from pymoo.visualization.scatter import Scatter

# Try to import magsimulator - handle both local and parent directory cases
try:
    import magsimulator
except ImportError:
    sys.path.append(os.path.dirname(os.path.abspath(__file__)))
    import magsimulator

# Optional: multiprocessing (not using StarmapParallelization anymore)
from multiprocessing import Pool, cpu_count


def add_colorbar(mappable):
    """Add colorbar to matplotlib plot"""
    from mpl_toolkits.axes_grid1 import make_axes_locatable
    last_axes = plt.gca()
    ax = mappable.axes
    fig = ax.figure
    divider = make_axes_locatable(ax)
    cax = divider.append_axes("right", size="5%", pad=0.05)
    cbar = fig.colorbar(mappable, cax=cax)
    plt.sca(last_axes)
    return cbar


class MultiObjectiveMixedVariableProblem(ElementwiseProblem):
    """
    Genetic Algorithm optimization problem for passive shimming.
    
    Optimizes:
    - Rotation angles for magnets in each ring position
    - Binary placement decisions (place magnet or not)
    
    Minimizes:
    - Field inhomogeneity (in Hz)
    """

    def __init__(self, **kwargs):
        # Load field mapping data
        # UPDATE THESE PATHS to point to your data files!
        filename1 = 'map4_pos.mat'      # Sensor positions
        filename2 = 'slug_mapper_field.mat'    # Measured field
        
        # Try different relative paths
        for prefix in ['', '../', '../../field_mapping/', '../field_mapping/']:
            try:
                tmp = magsimulator.data_from_matlab(prefix + filename2)
                B_tmp = tmp['field_matrix']
                self.B_background = B_tmp[:, 0:3]
                
                tmp = magsimulator.data_from_matlab(prefix + filename1)
                self.sensor_points = tmp['pos']
                print(f"Loaded field data from: {prefix}{filename2}")
                break
            except:
                continue
        else:
            raise FileNotFoundError(
                f"Could not find {filename1} and {filename2}. "
                "Please update the paths in the script."
            )
        
        # Calculate initial homogeneity
        B_tmp1 = self.B_background - np.mean(self.B_background, axis=0)
        eta = 42580 * np.std(B_tmp1[:, 0])
        print(f'Initial B0 homogeneity: {eta:.1f} Hz')
        
        # Shim magnet configuration
        self.cube_side_length = 3       # mm - shim magnet size
        self.mags_per_ring = 10         # magnets per ring
        self.rmin = 66.5                # mm - radius for shim placement
        
        # Z positions for shim rings (avoiding center imaging region)
        self.zpos = np.append(
            np.arange(-151, -69, 3),    # Negative Z side
            np.arange(70, 154, 3)        # Positive Z side
        )
        self.nrings = len(self.zpos)
        
        print(f"Configuration:")
        print(f"  Shim magnet size: {self.cube_side_length} mm")
        print(f"  Magnets per ring: {self.mags_per_ring}")
        print(f"  Shim radius: {self.rmin} mm")
        print(f"  Number of rings: {self.nrings}")
        print(f"  Z positions: {self.zpos[0]} to {self.zpos[-1]} mm")
        
        # Define optimization variables
        variables = dict()
        
        # Rotation for each position in a ring (0, 90, 180, 270 degrees)
        for k in range(self.mags_per_ring):
            variables[f"x{k:02}"] = Choice(options=list(np.r_[0:2*np.pi:np.pi/2]))
        
        # Binary placement for each magnet position
        total_positions = self.mags_per_ring * self.nrings
        for k in range(self.mags_per_ring * 2, self.mags_per_ring * (self.nrings + 2)):
            variables[f"x{k:02}"] = Binary()
        
        print(f"  Total optimization variables: {len(variables)}")
        
        super().__init__(vars=variables, n_ieq_constr=0, n_obj=1, **kwargs)

    def _evaluate(self, x, out, *args, **kwargs):
        """Evaluate one candidate solution."""
        
        rmin = self.rmin
        zrows = self.zpos
        
        # Extract rotation angles
        individual_rot_z = np.array([
            x[f"x{k:02}"] for k in range(self.mags_per_ring)
        ]).flatten()
        
        # Extract binary placement decisions
        binary_placement_each_mag = np.array([
            x[f"x{k:02}"] for k in range(
                self.mags_per_ring * 2,
                self.mags_per_ring * (self.nrings + 2)
            )
        ]).flatten()
        
        # Initialize sensor collection
        col_sensors = magpy.Collection(style_label='sensors')
        sensor1 = magpy.Sensor(position=self.sensor_points, style_size=2)
        col_sensors.add(sensor1)
        
        mag_vect = [1270, 0, 0]  # Magnetization vector (mT)
        magnets = magpy.Collection(style_label='magnets')
        
        # Angular positions around ring
        mintheta = 360 / self.mags_per_ring
        theta = np.linspace(0, 360 - mintheta, self.mags_per_ring) * np.pi / 180
        
        # Build magnet collection
        bb = 0
        for indx, jj in enumerate(zrows):
            for ii in range(len(theta)):
                if binary_placement_each_mag[bb]:
                    xx = rmin * np.cos(theta[ii])
                    yy = rmin * np.sin(theta[ii])
                    rotz = theta[ii] * 180 / np.pi + individual_rot_z[ii] * 180 / np.pi
                    
                    cube = magpy.magnet.Cuboid(
                        magnetization=mag_vect,
                        dimension=(self.cube_side_length, self.cube_side_length, self.cube_side_length)
                    )
                    cube.position = (xx, yy, self.cube_side_length / 2 + jj)
                    cube.xi = 0.04
                    cube.orientation = R.from_euler('zyx', [rotz, 0, 0], degrees=True)
                    magnets.add(cube)
                
                bb += 1
        
        # Calculate field and homogeneity
        if len(magnets) == 0:
            eta = 1e6
            meanB0 = 0
        else:
            B = col_sensors.getB(magnets)
            tmpB = self.B_background - np.mean(self.B_background, axis=0)
            BB = tmpB + B
            eta = 42580 * np.std(BB[:, 0])
            meanB0 = np.mean(self.B_background[:, 0] + B[:, 0])
        
        print(f'mean B0={np.round(meanB0, 4)} mT, homogeneity={np.round(eta, 4)} Hz')
        
        out["F"] = eta

    def get_mags(self, x):
        """Convert solution to magnet collection and ledger."""
        
        rmin = self.rmin
        zrows = self.zpos
        
        individual_rot_z = np.array([
            x[f"x{k:02}"] for k in range(self.mags_per_ring)
        ]).flatten()
        
        binary_placement_each_mag = np.array([
            x[f"x{k:02}"] for k in range(
                self.mags_per_ring * 2,
                self.mags_per_ring * (self.nrings + 2)
            )
        ]).flatten()
        
        col_sensors = magpy.Collection(style_label='sensors')
        sensor1 = magpy.Sensor(position=self.sensor_points, style_size=2)
        col_sensors.add(sensor1)
        
        mag_vect = [1270, 0, 0]
        magnets = magpy.Collection(style_label='magnets')
        
        mintheta = 360 / self.mags_per_ring
        theta = np.linspace(0, 360 - mintheta, self.mags_per_ring) * np.pi / 180
        
        point_list = []
        bb = 0
        
        for indx, jj in enumerate(zrows):
            for ii in range(len(theta)):
                if binary_placement_each_mag[bb]:
                    xx = rmin * np.cos(theta[ii])
                    yy = rmin * np.sin(theta[ii])
                    rotz = theta[ii] * 180 / np.pi + individual_rot_z[ii] * 180 / np.pi
                    
                    cube = magpy.magnet.Cuboid(
                        magnetization=mag_vect,
                        dimension=(self.cube_side_length, self.cube_side_length, self.cube_side_length)
                    )
                    cube.position = (xx, yy, self.cube_side_length / 2 + jj)
                    cube.xi = 0.04
                    cube.orientation = R.from_euler('zyx', [rotz, 0, 0], degrees=True)
                    magnets.add(cube)
                    
                    point_list.append([
                        xx, yy, self.cube_side_length / 2 + jj,
                        0, 0, rotz,
                        0, 0, 0, 0, 0,
                        self.cube_side_length, 0
                    ])
                
                bb += 1
        
        # Create ledger DataFrame
        tmp_df = pd.DataFrame(
            point_list,
            columns=['X-pos', 'Y-pos', 'Z-pos', 'X-rot', 'Y-rot', 'Z-rot',
                    'Searched', 'CostValue', 'Used', 'Placement_index',
                    'Bmag', 'Magnet_length', 'Tag']
        )
        
        cols_to_round = ['X-pos', 'Y-pos', 'Z-pos', 'X-rot', 'Y-rot', 'Z-rot',
                        'Searched', 'CostValue', 'Used', 'Placement_index',
                        'Bmag', 'Magnet_length']
        tmp_df[cols_to_round] = tmp_df[cols_to_round].round(3)
        
        # Calculate final field
        if len(magnets) == 0:
            B = np.zeros((len(self.sensor_points), 3))
            eta = 1e6
            meanB0 = 0
        else:
            B = col_sensors.getB(magnets)
            tmpB = self.B_background - np.mean(self.B_background, axis=0)
            BB = tmpB + B
            eta = 42580 * np.std(BB[:, 0])
            meanB0 = np.mean(self.B_background[:, 0] + B[:, 0])
        
        print(f'Final: mean B0={np.round(meanB0, 4)} mT, homogeneity={np.round(eta, 4)} Hz')
        
        return magnets, tmp_df, self.B_background, B, self.sensor_points


def main():
    """Main function to run the optimization."""
    
    print("=" * 70)
    print("PASSIVE SHIMMING OPTIMIZATION")
    print("=" * 70)
    
    # Create problem
    problem = MultiObjectiveMixedVariableProblem()
    
    # Create algorithm
    algorithm = MixedVariableGA(
        pop_size=100,
        survival=RankAndCrowdingSurvival()
    )
    
    # Run optimization
    print("\nStarting optimization (this may take several hours)...")
    print("-" * 70)
    
    res = minimize(
        problem,
        algorithm,
        ('n_gen', 20),  # Reduce this for testing (e.g., 50)
        verbose=True
    )
    
    print("-" * 70)
    print("\nOptimization complete!")
    
    # Extract results
    mag_vect = [1270, 0, 0]
    magnets, ledger, B_back, B_shim, sensor_pos = problem.get_mags(res.X)
    
    # Calculate final homogeneity
    B_total = (B_back - np.mean(B_back, axis=0)) + B_shim
    eta = 42580 * np.std(B_total[:, 0])
    meanB0 = np.mean(B_back[:, 0] + B_shim[:, 0])
    
    print(f"\nResults:")
    print(f"  Number of shim magnets: {len(ledger)}")
    print(f"  Final homogeneity: {eta:.1f} Hz")
    print(f"  Mean B0: {meanB0:.4f} mT")
    
    # Visualize
    try:
        magsimulator.plot_magnets3D(ledger)
    except Exception as e:
        print(f"3D visualization failed: {e}")
        print("Saving positions to file instead...")
    
    # Save results
    filename = f'passive_shim_eta_{np.round(eta, 4)}.xlsx'
    ledger.to_excel(filename, index=False)
    print(f"\nSaved results to: {filename}")
    
    # Save pickle for later use
    pickle_file = filename.replace('.xlsx', '.pkl')
    with open(pickle_file, 'wb') as f:
        pickle.dump({
            'ledger': ledger,
            'B_background': B_back,
            'B_shim': B_shim,
            'sensor_positions': sensor_pos,
            'eta': eta,
            'meanB0': meanB0
        }, f)
    print(f"Saved pickle to: {pickle_file}")
    
    return res, problem, magnets, ledger


if __name__ == "__main__":
    res, problem, magnets, ledger = main()
    
    # Optional: Export to CAD
    # try:
    #     import magcadexporter
    #     filename = f'passive_shim_eta_{np.round(res.F[0], 4)}.xlsx'
    #     magcadexporter.export_magnet_ledger_to_cad(filename, [0.2, 0.2, 0.2])
    # except Exception as e:
    #     print(f"CAD export failed: {e}")