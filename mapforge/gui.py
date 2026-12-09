"""The Windows window: pick a tile, press Generate, tick the ones you like, export to the game."""
from __future__ import annotations

import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from .tileprops import TILES, set_hiding
from .core import generate_variants, load_tile, save_tile, seam_error, tile_check
from .export import export_variants

SCALE = 3
SAMPLES = Path(__file__).resolve().parents[1] / "samples"
GAME_GUESS = Path(__file__).resolve().parents[3] if len(Path(__file__).resolve().parents) > 3 else Path(".")


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Tile Generator")
        self.geometry("1000x680")
        self.src: Image.Image | None = None
        self.results: list[Image.Image] = []
        self.keep: list[tk.BooleanVar] = []
        self._photos: list[ImageTk.PhotoImage] = []
        self.game_root = tk.StringVar(value=str(GAME_GUESS) if (GAME_GUESS / "project.godot").exists() else "")
        self.prop_tile = tk.StringVar(value="t  Tall grass")
        self.hides = tk.DoubleVar(value=0.0)
        self.kind = tk.StringVar(value="grass")
        self.count = tk.IntVar(value=8)
        self.strength = tk.DoubleVar(value=0.5)
        self.seed = tk.StringVar(value="")
        self.mode = tk.StringVar(value="rules")
        self.key = tk.StringVar(value="")
        self.status = tk.StringVar(value="Open a tile to start.")
        self._build()

    def _build(self) -> None:
        side = ttk.Frame(self, padding=10)
        side.pack(side="left", fill="y")
        ttk.Button(side, text="1. Open tile...", command=self.open_tile).pack(fill="x")
        self.src_label = ttk.Label(side)
        self.src_label.pack(pady=6)
        ttk.Label(side, text="How many").pack(anchor="w")
        ttk.Spinbox(side, from_=1, to=40, textvariable=self.count, width=6).pack(anchor="w")
        ttk.Label(side, text="How different (0 = close, 1 = wild)").pack(anchor="w", pady=(8, 0))
        ttk.Scale(side, from_=0.0, to=1.0, variable=self.strength, length=200).pack(anchor="w")
        ttk.Label(side, text="Seed (blank = random)").pack(anchor="w", pady=(8, 0))
        ttk.Entry(side, textvariable=self.seed, width=12).pack(anchor="w")
        ttk.Label(side, text="Mode").pack(anchor="w", pady=(8, 0))
        ttk.Radiobutton(side, text="Rules (free, instant)", variable=self.mode, value="rules").pack(anchor="w")
        ttk.Radiobutton(side, text="AI (OpenAI key needed)", variable=self.mode, value="ai").pack(anchor="w")
        ttk.Entry(side, textvariable=self.key, show="*", width=24).pack(anchor="w")
        ttk.Button(side, text="2. Generate", command=self.generate).pack(fill="x", pady=(12, 0))
        ttk.Separator(side).pack(fill="x", pady=10)
        ttk.Label(side, text="Tile kind in the game").pack(anchor="w")
        ttk.Combobox(side, textvariable=self.kind, values=["grass", "path", "water"], width=12).pack(anchor="w")
        ttk.Label(side, text="Game folder").pack(anchor="w", pady=(6, 0))
        ttk.Entry(side, textvariable=self.game_root, width=28).pack(anchor="w")
        ttk.Button(side, text="Browse...", command=self.pick_game).pack(anchor="w")
        ttk.Button(side, text="3. Export ticked to game", command=self.export_game).pack(fill="x", pady=(10, 0))
        ttk.Separator(side).pack(fill="x", pady=10)
        ttk.Label(side, text="Hiding places").pack(anchor="w")
        ttk.Label(side, text="Pick a tile and say how well it hides\nwhoever stands in it.",
                  foreground="#555").pack(anchor="w")
        ttk.Combobox(side, textvariable=self.prop_tile,
                     values=[f"{ch}  {name}" for ch, name in TILES.items()], width=16).pack(anchor="w")
        ttk.Scale(side, from_=0.0, to=1.0, variable=self.hides, length=200,
                  command=lambda _v: self.hides_label.configure(
                      text=f"hides {self.hides.get():.2f}")).pack(anchor="w")
        self.hides_label = ttk.Label(side, text="hides 0.00")
        self.hides_label.pack(anchor="w")
        ttk.Button(side, text="Save hiding to game", command=self.save_hiding).pack(fill="x", pady=(4, 0))
        ttk.Button(side, text="Save ticked to a folder...", command=self.save_folder).pack(fill="x", pady=2)
        row = ttk.Frame(side)
        row.pack(fill="x", pady=6)
        ttk.Button(row, text="Tick all", command=lambda: self._tick(True)).pack(side="left")
        ttk.Button(row, text="Tick none", command=lambda: self._tick(False)).pack(side="left", padx=4)
        ttk.Label(side, textvariable=self.status, wraplength=210, foreground="#555").pack(anchor="w", pady=8)
        main = ttk.Frame(self)
        main.pack(side="left", fill="both", expand=True)
        canvas = tk.Canvas(main, background="#222")
        bar = ttk.Scrollbar(main, orient="vertical", command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        self.grid_frame = ttk.Frame(canvas)
        canvas.create_window((0, 0), window=self.grid_frame, anchor="nw")
        self.grid_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))

    def open_tile(self) -> None:
        path = filedialog.askopenfilename(title="Pick a tile", filetypes=[("Images", "*.png *.jpg *.webp")],
                                          initialdir=str(SAMPLES))
        if not path:
            return
        self.src = load_tile(path)
        stem = Path(path).stem.lower()
        for k in ("grass", "path", "water"):
            if k in stem:
                self.kind.set(k)
        ph = ImageTk.PhotoImage(self.src.resize((self.src.width * 2, self.src.height * 2), Image.NEAREST))
        self._src_photo = ph
        self.src_label.configure(image=ph)
        self.status.set(f"{Path(path).name}  {self.src.width}x{self.src.height}")

    def generate(self) -> None:
        if self.src is None:
            messagebox.showinfo("Tile Generator", "Open a tile first.")
            return
        seed = int(self.seed.get()) if self.seed.get().strip().isdigit() else None
        self.status.set("Working...")
        src, count, strength, mode, key = self.src, int(self.count.get()), float(self.strength.get()), self.mode.get(), self.key.get()

        def work() -> None:
            try:
                if mode == "ai":
                    from .ai import ai_variants
                    tiles = ai_variants(src, count, key or None)
                else:
                    tiles = generate_variants(src, count, strength, seed)
                self.after(0, lambda: self.show(tiles))
            except Exception as e:  # noqa: BLE001
                self.after(0, lambda: (self.status.set("Failed."), messagebox.showerror("Tile Generator", str(e))))

        threading.Thread(target=work, daemon=True).start()

    def show(self, tiles: list[Image.Image]) -> None:
        for w in self.grid_frame.winfo_children():
            w.destroy()
        self.results = tiles
        self.keep = [tk.BooleanVar(value=True) for _ in tiles]
        self._photos = []
        per_row = 4
        for i, t in enumerate(tiles):
            ph = ImageTk.PhotoImage(t.resize((t.width * SCALE, t.height * SCALE), Image.NEAREST))
            self._photos.append(ph)
            cell = ttk.Frame(self.grid_frame, padding=6)
            cell.grid(row=i // per_row, column=i % per_row)
            lbl = ttk.Label(cell, image=ph)
            lbl.pack()
            lbl.bind("<Button-1>", lambda e, k=i: self.preview_tiling(k))
            ttk.Checkbutton(cell, text=f"v{i + 1}  seam {seam_error(t):.0f}", variable=self.keep[i]).pack()
        self.status.set(f"{len(tiles)} variants. Click one to see it repeated; untick the ones you don't want.")

    def preview_tiling(self, i: int) -> None:
        win = tk.Toplevel(self)
        win.title(f"Variant {i + 1} repeated 4x4")
        big = tile_check(self.results[i], 4)
        ph = ImageTk.PhotoImage(big.resize((big.width * 2, big.height * 2), Image.NEAREST))
        lbl = ttk.Label(win, image=ph)
        lbl.image = ph
        lbl.pack()

    def _kept(self) -> list[Image.Image]:
        return [t for t, k in zip(self.results, self.keep) if k.get()]

    def _tick(self, on: bool) -> None:
        for k in self.keep:
            k.set(on)

    def save_hiding(self) -> None:
        """Writes the hiding value for the chosen tile into the game's tile properties."""
        root = self.game_root.get().strip()
        if not root:
            self.status.set("Pick the game folder first.")
            return
        tile = self.prop_tile.get().strip().split(" ")[0]
        try:
            set_hiding(root, tile, self.hides.get())
        except (ValueError, OSError) as e:
            self.status.set(str(e))
            return
        self.status.set(f"{TILES.get(tile, tile)} now hides {self.hides.get():.2f}")

    def pick_game(self) -> None:
        d = filedialog.askdirectory(title="Pick the game folder (the one with project.godot)")
        if d:
            self.game_root.set(d)

    def export_game(self) -> None:
        root = self.game_root.get()
        if not (Path(root) / "project.godot").exists():
            messagebox.showerror("Tile Generator", "Pick the game folder (the one containing project.godot).")
            return
        kept = self._kept()
        if not kept:
            return
        paths = export_variants(kept, self.kind.get(), root)
        self.status.set(f"Exported {len(kept)} as '{self.kind.get()}'. Open the game in Godot once so it imports them.")
        messagebox.showinfo("Tile Generator", f"Exported {len(kept)} tiles ({paths[0]} ...).")

    def save_folder(self) -> None:
        d = filedialog.askdirectory(title="Save into folder")
        if not d:
            return
        for i, t in enumerate(self._kept(), 1):
            save_tile(t, Path(d) / f"{self.kind.get()}_v{i:02d}.png")
        self.status.set(f"Saved to {d}")


def run() -> None:
    App().mainloop()
