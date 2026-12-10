import os
import sys
import itertools


def get_grid_parameters(grid):
    '''
    The parameter definitions (list of dicts with "name", "mod", ...) of a grid,
    for both grid formats (see get_grid_points).
    '''
    return grid['parameters'] if isinstance(grid, dict) else grid


def get_grid_point_names(grid):
    '''The names of the points of a grid with explicit points (see get_grid_points), or None for a product grid.'''
    return list(grid['points'].keys()) if isinstance(grid, dict) else None


def get_grid_points(grid):
    '''
    Get all points in the grid.
    Two grid formats are supported:
    - a list of parameters (product grid, see below): all combinations of the parameter values;
    - a dict with explicit points (e.g. to compare a few known parameter sets):
        {
            "parameters": [{"name": ..., "mod": ..., "default": ...}, ...]  (as below, "values" not needed),
            "points": {point name: {parameter name: value, ...}, ...}
        }
      Each point gets the given values, and the "default" value for parameters it does not list.
      The points are returned in the given order (their names: see get_grid_point_names).
    Input arguments: grid of the following form:
        [
            {
                "name": parameter name
                "mod": modifier string for cmsRun config (with template VALUE)
                "values": values that this parameter takes
            },
            ...
        ]
    Returns: list of grid points in the following form:
        [
            {parameter name: {"value": value, "mod": modifier string}}
        ]
    '''

    # explicit points
    if isinstance(grid, dict):
        params = grid['parameters']
        paramnames = [param['name'] for param in params]
        gridpoints = []
        for pointname, point in grid['points'].items():
            unknown = [name for name in point if name not in paramnames]
            if len(unknown) > 0: raise Exception(f'Point {pointname}: unknown parameter(s) {unknown}.')
            gridpoint = {}
            for param in params:
                if param['name'] in point: val = point[param['name']]
                elif 'default' in param: val = param['default']
                else: raise Exception(f'Point {pointname}: no value and no default for parameter {param["name"]}.')
                gridpoint[param['name']] = {'value': val, 'mod': param['mod'].replace('VALUE', str(val))}
            gridpoints.append(gridpoint)
        return gridpoints

    # loop over all combinations of values
    allvalues = [param["values"] for param in grid]
    paramnames = [param["name"] for param in grid]
    parammods = [param["mod"] for param in grid]
    combinations = itertools.product(*allvalues)
    gridpoints = []
    for valueset in combinations:
        
        # make gridpoint
        modifiers = [mod.replace("VALUE", str(val)) for mod, val in zip(parammods, valueset)]
        gridpoint = {name: {"value": val, "mod": mod} for name, val, mod in zip(paramnames, valueset, modifiers)}
        gridpoints.append(gridpoint)

    return gridpoints
