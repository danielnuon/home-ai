# Marker that records the vault move

`write_marker` in `src/aiplatform/vault/cutover.py` writes the small file that says the personal
database has moved to the vault: when, and how many rows of each table. It never replaces an
existing marker, and a write that fails leaves no file behind. Nothing calls it yet; the desk
command (mg4, mg6) will. No desk step.
