"""Where your data lives.

The dashboard reads and writes a single data directory — progress files,
track configs, logs. Point DASHBOARD_DATA anywhere you like (it can be a
folder inside a notes vault, a synced directory, or just ./data).
"""
import os

DASHBOARD_DATA = os.path.expanduser(os.environ.get("DASHBOARD_DATA", "./data"))
