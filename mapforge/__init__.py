"""mapforge: tiles and maps for game levels. Tile variants (rules + optional AI), WFC savanna map
generator, CLI, local API, MCP server and a Windows GUI."""
from .core import generate_variants, tile_check, seam_error, load_tile, save_tile  # noqa: F401
from .mapgen import generate_map, validate_rows, render_preview  # noqa: F401

__version__ = "0.2.0"
