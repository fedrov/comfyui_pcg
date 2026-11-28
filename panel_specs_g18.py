"""
Panel specs for group g18 (format: see the docstring at the top of panel_specs.py): the Houdini 22 gap nodes
(nodes_h22.py) -- Quad Remesh, Walk on Surface, PBD Solver, the Gaussian splat nodes, Ocean Foam, Pond, COP Paint.
"""


def _m(*pairs):
    return dict(zip(pairs[0::2], pairs[1::2]))


SPECS = {
    "PCG_QuadRemesh": {
        "order": ["target_length", "all_quads", "iterations", "feature_angle", "keep_boundary", "max_corner_error",
                  "smooth_iterations"],
        "inputs": {
            "target_length": {"label": "Target Edge Length", "help": "0: the input's mean edge length"},
            "all_quads": {"label": "All Quads", "help": "Split every face into quads (no triangles left); off: "
                                                        "paired quads with some triangles"},
            "iterations": {"label": "Remesh Iterations", "section": "Advanced", "sep": True},
            "feature_angle": {"label": "Feature Angle", "help": "Edges sharper than this are kept"},
            "keep_boundary": {"label": "Keep Boundary"},
            "max_corner_error": {"label": "Max Corner Error", "help": "A triangle pair becomes a quad only if every "
                                                                      "corner is within this many degrees of 90"},
            "smooth_iterations": {"label": "Smooth Iterations", "disable": "{ all_quads == 0 }"},
        },
    },
    "PCG_WalkOnSurface": {
        "order": ["mode", "dir_x", "dir_y", "dir_z", "attribute", "descend", "step", "steps", "output"],
        "inputs": {
            "mode": {"label": "Direction", "menu": _m("direction", "Constant Direction", "attribute",
                                                      "Vector Attribute", "gradient", "Attribute Gradient",
                                                      "start", "Start Point Heading")},
            "dir_x": {"row": {"kind": "vector", "members": ["dir_x", "dir_y", "dir_z"], "label": "Direction"},
                      "hide": "{ mode != direction }"},
            "attribute": {"label": "Attribute", "hide": "{ mode == direction }"},
            "descend": {"label": "Descend", "hide": "{ mode != gradient }", "help": "Walk downhill"},
            "step": {"label": "Step Size", "sep": True},
            "steps": {"label": "Max Steps"},
            "output": {"label": "Output", "menu": _m("trails", "Trails", "points", "End Points")},
        },
    },
    "PCG_PBDSolver": {
        "order": ["pin_group", "frames", "fps", "substeps", "iterations", "stretch_stiffness", "bend_stiffness",
                  "gravity", "drag", "ground", "ground_height", "thickness", "friction"],
        "inputs": {
            "pin_group": {"label": "Pin Points"},
            "frames": {"label": "Frames", "section": "Time", "sep": True},
            "fps": {"label": "FPS"},
            "substeps": {"label": "Substeps"},
            "iterations": {"label": "Constraint Iterations"},
            "stretch_stiffness": {"label": "Stretch Stiffness", "section": "Constraints", "sep": True},
            "bend_stiffness": {"label": "Bend Stiffness", "help": "0: no bending constraints"},
            "gravity": {"label": "Gravity", "section": "Forces", "sep": True},
            "drag": {"label": "Drag"},
            "ground": {"label": "Ground Plane", "section": "Collisions", "sep": True},
            "ground_height": {"label": "Ground Height", "disable": "{ ground == 0 }"},
            "thickness": {"label": "Thickness"},
            "friction": {"label": "Friction"},
        },
    },
    "PCG_SplatsImport": {
        "order": ["filename", "rotate_x", "rotate_y", "rotate_z", "scale"],
        "inputs": {
            "filename": {"label": "File"},
            "rotate_x": {"row": {"kind": "vector", "members": ["rotate_x", "rotate_y", "rotate_z"],
                                 "label": "Rotate"}, "help": "Trainers' clouds are often upside down: X 180"},
            "scale": {"label": "Uniform Scale"},
        },
    },
    "PCG_SplatsExport": {
        "order": ["filename"],
        "inputs": {"filename": {"label": "Output File", "help": "Under ComfyUI/output/; .ply is added"}},
    },
    "PCG_SplatsEdit": {
        "order": ["tx", "ty", "tz", "rx", "ry", "rz", "uniform_scale", "crop", "center_x", "center_y", "center_z",
                  "size_x", "size_y", "size_z", "radius", "invert", "min_opacity", "max_scale"],
        "inputs": {
            "tx": {"row": {"kind": "vector", "members": ["tx", "ty", "tz"], "label": "Translate"}},
            "rx": {"row": {"kind": "vector", "members": ["rx", "ry", "rz"], "label": "Rotate"}},
            "uniform_scale": {"label": "Uniform Scale"},
            "crop": {"label": "Crop", "menu": _m("none", "None", "box", "Box", "sphere", "Sphere"),
                     "section": "Crop", "sep": True},
            "center_x": {"row": {"kind": "vector", "members": ["center_x", "center_y", "center_z"],
                                 "label": "Center"}, "hide": "{ crop == none }"},
            "size_x": {"row": {"kind": "vector", "members": ["size_x", "size_y", "size_z"], "label": "Size"},
                       "hide": "{ crop != box }"},
            "radius": {"label": "Radius", "hide": "{ crop != sphere }"},
            "invert": {"label": "Keep Outside", "hide": "{ crop == none }"},
            "min_opacity": {"label": "Min Opacity", "section": "Clean", "sep": True},
            "max_scale": {"label": "Max Scale", "help": "0: no limit"},
        },
    },
    "PCG_SplatsRender": {
        "order": ["sh_degree", "scale_mult", "opacity_mult", "background"],
        "inputs": {
            "sh_degree": {"label": "SH Degree", "help": "0: base colour only; up to 3 (view-dependent)"},
            "scale_mult": {"label": "Scale Multiplier"},
            "opacity_mult": {"label": "Opacity Multiplier"},
            "background": {"label": "Background", "kind": "colorstr"},
        },
    },
    "PCG_COPOceanFoam": {
        "order": ["size", "wind_speed", "wind_direction", "amplitude", "align", "small_cut", "time", "choppiness",
                  "rand_seed", "threshold", "history", "step", "decay", "generation", "breakup", "breakup_scale",
                  "out_layer", "resolution_x", "resolution_y"],
        "inputs": {
            "size": {"label": "Grid Size", "section": "Spectrum", "help": "Same as the Ocean node: the same waves"},
            "wind_speed": {"label": "Wind Speed"},
            "wind_direction": {"label": "Wind Direction"},
            "amplitude": {"label": "Amplitude"},
            "align": {"label": "Directional Bias"},
            "small_cut": {"label": "Cutoff"},
            "time": {"label": "Time"},
            "choppiness": {"label": "Chop"},
            "rand_seed": {"label": "Seed"},
            "threshold": {"label": "Foam Threshold"},
            "history": {"label": "History (s)", "help": "0: Ocean's instantaneous foam"},
            "step": {"label": "Step (s)"},
            "decay": {"label": "Decay (s)", "help": "How long foam lingers"},
            "generation": {"label": "Generation"},
            "breakup": {"label": "Breakup"},
            "breakup_scale": {"label": "Breakup Scale (m)", "disable": "{ breakup == 0 }"},
            "out_layer": {"label": "Output Layer", "sep": True},
            "resolution_x": {"row": {"kind": "vector", "members": ["resolution_x", "resolution_y"],
                                     "label": "Resolution"}},
        },
    },
    "PCG_COPPond": {
        "order": ["size", "time", "rain_rate", "drop_radius", "drop_depth", "wave_speed", "damping", "rand_seed",
                  "out_layer", "resolution_x", "resolution_y"],
        "inputs": {
            "size": {"label": "Size (m)"},
            "time": {"label": "Time (s)"},
            "rain_rate": {"label": "Rain Rate", "section": "Rain", "sep": True, "help": "Drops per m² per second"},
            "drop_radius": {"label": "Drop Radius (m)"},
            "drop_depth": {"label": "Drop Depth (m)"},
            "wave_speed": {"label": "Wave Speed (m/s)", "section": "Water", "sep": True},
            "damping": {"label": "Damping"},
            "rand_seed": {"label": "Seed"},
            "out_layer": {"label": "Output Layer", "sep": True},
            "resolution_x": {"row": {"kind": "vector", "members": ["resolution_x", "resolution_y"],
                                     "label": "Resolution"}},
        },
    },
    "PCG_COPPaint": {
        "order": ["strokes", "default_layer", "spacing", "resolution_x", "resolution_y"],
        "inputs": {
            "strokes": {"label": "Strokes", "kind": "code", "help": "Written by the Paint dialog (JSON)"},
            "default_layer": {"label": "Default Layer"},
            "spacing": {"label": "Dab Spacing", "help": "Dabs every Spacing x radius along a stroke"},
            "resolution_x": {"row": {"kind": "vector", "members": ["resolution_x", "resolution_y"],
                                     "label": "Resolution"}, "help": "Without an input image"},
        },
    },
    "PCG_COPImportMask": {
        "order": ["layer", "batch_index"],
        "inputs": {
            "layer": {"label": "Layer"},
            "batch_index": {"label": "Batch Index", "help": "Which mask of a batch"},
        },
    },
}
