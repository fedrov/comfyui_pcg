# Contributing

Thanks for taking the time to contribute. Bug reports with a minimal workflow are the most useful thing you can send.

## Reporting a bug

Open an issue with:

- what you did, what you expected and what happened (a screenshot of the graph helps);
- the smallest workflow `.json` that reproduces it;
- ComfyUI version, OS, and how you installed this pack;
- for behaviour that differs from Houdini: the Houdini node and parameters you compared against.

## Development setup

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/fedrov/comfyui_pcg.git
cd comfyui_pcg
python -m pip install -r requirements.txt scipy manifold3d fonttools
npm install                      # only for the frontend test suites
python tests/run_tests.py --js   # all suites except the ones that need a running ComfyUI
```

The tests do not need ComfyUI: `tests/fakecomfy.py` stubs the few ComfyUI modules the nodes import.

On the Windows portable ComfyUI, `tools/run_tests.bat` runs the suites with its own Python (`--full` adds the
production workflows). `--logs <folder>` writes each suite's whole output to a file. On GitHub every push and pull
request runs the quick suites; the production workflows run on pushes to `main`, nightly, and by hand from the Actions
tab, and their output is kept as an artifact.

## Where things are

- `nodes_common.py`: the shared layer every node module imports (socket types, widget helpers, geo module aliases).
- The node classes, by kind: `nodes_sop_generate.py`, `nodes_sop_modify.py`, `nodes_sop_attribute.py`,
  `nodes_sop_utility.py` (groups, scattering, conversion, loops, UVs, deformers, topology), `nodes_render.py`
  (Geometry Preview, cameras, passes, mesh import / export), `nodes_cop.py` and `nodes_cop2.py` (COP), `nodes_vol.py`
  (volumes / VDB); the later batches `nodes_sop2.py`, `nodes_sop3.py` and `nodes_h22.py` register their own nodes with
  a `_node` decorator.
- `nodes.py` is the registry: it imports every class back (`nodes.PCG_Grid` keeps working) and merges the batches'
  tables into `NODE_CLASS_MAPPINGS`.
- `geo/` is the geometry and image code the nodes call (no ComfyUI imports); `web/` the frontend; `panel_specs_g*.py`
  the parameter panels' layout; `tests/make_workflows.py` writes every example workflow.

## Conventions

- **Never break saved workflows.** ComfyUI stores widget values by position, so new widgets go at the *end* of
  `INPUT_TYPES`, and their default must reproduce the old behaviour.
- **Tests come with the change.** Prefer analytic checks (a value you can derive by hand) over snapshots, and add a
  negative control that proves the check can fail.
- **Docs stay in sync.** Node prose lives in `docs/_data/nodes/*.json`; after changing a node run
  `python docs/build_docs.py`. `tests/test_docs.py` fails if a node or parameter is undocumented or the generated pages
  are stale.
- Code, comments and UI text are in English.
- The heavy production-workflow suite (`tests/test_prod_workflows.py`) needs several GB of RAM; run it on its own.
- Rendered pictures in the docs (`docs/examples/images`) are WebP (quality 90): a 1600 x 900 render is a few hundred kB
  instead of 2 MB as PNG, and the history grows by that much each time one is re-rendered.

## Pull requests

Keep a PR to one topic, describe the behaviour change, and mention which suites you ran. By submitting a pull request
you agree that your contribution is licensed under the Apache License 2.0.
