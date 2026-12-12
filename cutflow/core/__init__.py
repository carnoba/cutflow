"""cutflow v2 render core.

One timeline in, one encode out. Modules in this package never build a second
encoder path: `render.py` is the only place that writes a final master.
"""
