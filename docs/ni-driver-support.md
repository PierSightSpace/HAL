# NI driver / Python support (T3.4 finding)

Checked 2026-06-12. Sources are PyPI package metadata.

| Package | Latest (as checked) | requires-python | Classifies 3.13 | Classifies 3.14 |
|---------|---------------------|-----------------|:---------------:|:---------------:|
| `nidaqmx` | 1.5.x / 1.6.0.dev | `>=3.9,<4.0` | yes | **yes** |
| `nifgen` (nimi-python) | 1.4.9 (2025-02-26) | `>=3.9` | yes | not yet |
| `pyvisa` | current | current CPython | yes | yes |

## Conclusion

- **Bench machine: pin Python 3.13.** It is covered by all three packages,
  including `nifgen`'s classified set. `nifgen` will *install* on 3.14
  (`requires-python >=3.9`, pure-Python ctypes/gRPC wrapper) but NI has not yet
  classified/tested 3.14, so avoid it on the bench until a newer `nifgen` ships.
- **Dev machine: unaffected.** The simulated stack imports zero NI packages
  (enforced by `tests/test_no_ni_import.py`), so the dev box runs on any
  Python ≥3.11 — currently 3.14.5.

## Beyond the Python packages

The Python packages are thin wrappers; each also needs the corresponding **NI
runtime** installed on the bench machine (not a pip dependency):
- NI-DAQmx runtime → 6509, 6537, 6323, 6739
- NI-FGEN runtime → 5412
- NI-VISA runtime → 8431

Re-check this table when upgrading drivers or bumping the bench Python version.
