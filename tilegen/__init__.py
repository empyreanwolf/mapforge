"""Tile variant generator. Core library (rules + optional AI), CLI, local API and a Windows GUI."""
from .core import generate_variants, tile_check, seam_error, load_tile, save_tile  # noqa: F401

__version__ = "0.1.0"
