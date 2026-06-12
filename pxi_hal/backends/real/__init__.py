"""Real backend — thin adapters over NI-DAQmx / NI-FGEN / NI-VISA.

IMPORTANT: this module must remain importable on a machine with NO NI software.
Do not import nidaqmx / nifgen / pyvisa at module scope here or in submodules;
import them lazily inside adapter ``_open`` methods. Real adapters are added in
Phase 3.
"""
