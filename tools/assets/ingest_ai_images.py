#!/usr/bin/env python3
"""Ingest user-generated AI illustrations from 草稿/ai-images/01.*..48.* into webpage/ and frontend/.

Supports incremental runs: only processes images that currently exist in 草稿/ai-images/.
Automatically center-crops to target aspect ratio, optimizes to WebP (webpage) and JPG (backend/app),
and prints a concise manifest of updated assets.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import NamedTuple

try:
    from PIL import Image, ImageOps
except ImportError:
    print("ERROR: Pillow is required. Install with: python3 -m pip install pillow", file=sys.stderr)
    sys.exit(1)

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SRC = ROOT / "草稿" / "ai-images"


class TargetSpec(NamedTuple):
    num: int
    group: str
    slug: str
    size: tuple[int, int]
    outputs: list[tuple[str, str, int]]  # (relative path from ROOT, format, quality)


SPECS: list[TargetSpec] = [
    # Group A: 12 topic covers (shared across webpage/asset/images & frontend/assets-src/images)
    TargetSpec(1, "A", "AI技术", (800, 600), [
        ("frontend/assets-src/images/AI技术.jpg", "JPEG", 84),
        ("webpage/asset/images/AI技术.png", "PNG", 90),
        ("webpage/assets/editorial/topic-01-ai.webp", "WEBP", 82),
    ]),
    TargetSpec(2, "A", "住房", (800, 600), [
        ("frontend/assets-src/images/住房.jpg", "JPEG", 84),
        ("webpage/asset/images/住房.png", "PNG", 90),
        ("webpage/assets/editorial/topic-02-housing.webp", "WEBP", 82),
    ]),
    TargetSpec(3, "A", "党和国家", (800, 600), [
        ("frontend/assets-src/images/党和国家.jpg", "JPEG", 84),
        ("webpage/asset/images/党和国家.png", "PNG", 90),
        ("webpage/assets/editorial/topic-03-state.webp", "WEBP", 82),
    ]),
    TargetSpec(4, "A", "公共生活", (800, 600), [
        ("frontend/assets-src/images/公共生活.jpg", "JPEG", 84),
        ("webpage/asset/images/公共生活.png", "PNG", 90),
        ("webpage/assets/editorial/topic-04-public-life.webp", "WEBP", 82),
    ]),
    TargetSpec(5, "A", "共产党", (800, 600), [
        ("frontend/assets-src/images/共产党.jpg", "JPEG", 84),
        ("webpage/asset/images/共产党.png", "PNG", 90),
        ("webpage/assets/editorial/topic-05-party.webp", "WEBP", 82),
    ]),
    TargetSpec(6, "A", "医保社保", (800, 600), [
        ("frontend/assets-src/images/医保社保.jpg", "JPEG", 84),
        ("webpage/asset/images/医保社保.png", "PNG", 90),
        ("webpage/assets/editorial/topic-06-healthcare.webp", "WEBP", 82),
    ]),
    TargetSpec(7, "A", "就业", (800, 600), [
        ("frontend/assets-src/images/就业.jpg", "JPEG", 84),
        ("webpage/asset/images/就业.png", "PNG", 90),
        ("webpage/assets/editorial/topic-07-jobs.webp", "WEBP", 82),
    ]),
    TargetSpec(8, "A", "政策解读", (800, 600), [
        ("frontend/assets-src/images/政策解读.jpg", "JPEG", 84),
        ("webpage/asset/images/政策解读.png", "PNG", 90),
        ("webpage/assets/editorial/topic-08-policy.webp", "WEBP", 82),
    ]),
    TargetSpec(9, "A", "消费补贴", (800, 600), [
        ("frontend/assets-src/images/消费补贴.jpg", "JPEG", 84),
        ("webpage/asset/images/消费补贴.png", "PNG", 90),
        ("webpage/assets/editorial/topic-09-consumption.webp", "WEBP", 82),
    ]),
    TargetSpec(10, "A", "社会民生", (800, 600), [
        ("frontend/assets-src/images/社会民生.jpg", "JPEG", 84),
        ("webpage/asset/images/社会民生.png", "PNG", 90),
        ("webpage/assets/editorial/topic-10-livelihood.webp", "WEBP", 82),
    ]),
    TargetSpec(11, "A", "科技产业", (800, 600), [
        ("frontend/assets-src/images/科技产业.jpg", "JPEG", 84),
        ("webpage/asset/images/科技产业.png", "PNG", 90),
        ("webpage/assets/editorial/topic-11-tech.webp", "WEBP", 82),
    ]),
    TargetSpec(12, "A", "绿色发展", (800, 600), [
        ("frontend/assets-src/images/绿色发展.jpg", "JPEG", 84),
        ("webpage/asset/images/绿色发展.png", "PNG", 90),
        ("webpage/assets/editorial/topic-12-green.webp", "WEBP", 82),
    ]),
    # Group B: 6 special briefing banners (16:9)
    *[
        TargetSpec(
            13 + i,
            "B",
            slug,
            (1280, 720),
            [
                (f"webpage/assets/editorial/feature-{slug}.webp", "WEBP", 82),
                (f"frontend/assets-src/images/editorial/feature-{slug}.jpg", "JPEG", 82),
            ],
        )
        for i, slug in enumerate(["economy", "livelihood", "youth-jobs", "ai-frontier", "green-future", "theory"])
    ],
    # Group C: 8 article / major-event default pool (16:9)
    *[
        TargetSpec(
            19 + i,
            "C",
            slug,
            (1280, 720),
            [
                (f"webpage/assets/editorial/article-{slug}.webp", "WEBP", 82),
                (f"frontend/assets-src/images/editorial/article-{slug}.jpg", "JPEG", 82),
            ],
        )
        for i, slug in enumerate([
            "major-event", "policy-deep", "macro-data", "city-transit",
            "education", "eldercare", "global", "history",
        ])
    ],
    # Group D: 8 portal & Ajin editorial headers (16:9)
    *[
        TargetSpec(
            27 + i,
            "D",
            slug,
            (1280, 720),
            [(f"webpage/assets/editorial/scene-{slug}.webp", "WEBP", 84)],
        )
        for i, slug in enumerate([
            "ajin-music", "ajin-code", "ajin-story", "ajin-thinking",
            "about-hero", "weekly-cover", "changelog-hero", "promo-fallback",
        ])
    ],
    # Group E: 8 empty/feedback state illustrations (4:3)
    *[
        TargetSpec(
            35 + i,
            "E",
            slug,
            (640, 480),
            [
                (f"webpage/assets/editorial/state-{slug}.webp", "WEBP", 82),
                (f"frontend/assets-src/images/editorial/state-{slug}.jpg", "JPEG", 82),
            ],
        )
        for i, slug in enumerate([
            "no-search", "no-favorites", "no-history", "no-ask",
            "offline", "today-done", "login-welcome", "not-found",
        ])
    ],
    # Group F: 6 App ambient backgrounds (16:10, lightweight)
    *[
        TargetSpec(
            43 + i,
            "F",
            slug,
            (960, 600),
            [(f"frontend/static/illustrations/app-{slug}.webp", "WEBP", 76)],
        )
        for i, slug in enumerate([
            "today-bg", "discover-bg", "shelf-entry-bg", "ask-guide-bg",
            "profile-bg", "about-seal-bg",
        ])
    ],
]

EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp")


def find_source(src_dir: Path, num: int) -> Path | None:
    prefixes = (f"{num:02d}", str(num))
    for prefix in prefixes:
        for ext in EXTENSIONS:
            cand = src_dir / f"{prefix}{ext}"
            if cand.exists():
                return cand
        for cand in sorted(src_dir.glob(f"{prefix}[_-]*")):
            if cand.suffix.lower() in EXTENSIONS and cand.is_file():
                return cand
    return None


def process_spec(spec: TargetSpec, src_path: Path, dry_run: bool) -> list[str]:
    written: list[str] = []
    with Image.open(src_path) as im:
        im = ImageOps.exif_transpose(im)
        fitted = ImageOps.fit(im.convert("RGB"), spec.size, method=Image.Resampling.LANCZOS)
        for rel_out, fmt, quality in spec.outputs:
            out_path = ROOT / rel_out
            if not dry_run:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                if fmt == "WEBP":
                    fitted.save(out_path, format="WEBP", quality=quality, method=6)
                elif fmt == "JPEG":
                    fitted.save(out_path, format="JPEG", quality=quality, optimize=True, progressive=True)
                else:
                    fitted.save(out_path, format="PNG", optimize=True)
            size_kb = (out_path.stat().st_size / 1024) if out_path.exists() else 0.0
            written.append(f"  -> {rel_out} ({spec.size[0]}x{spec.size[1]}, {size_kb:.1f} KB)")
    return written


def main() -> int:
    parser = argparse.ArgumentParser(description="Ingest AI generated illustrations for Jianwen.")
    parser.add_argument("--src", type=Path, default=DEFAULT_SRC, help="Source directory containing 01..48 images")
    parser.add_argument("--dry-run", action="store_true", help="Preview matches without writing files")
    args = parser.parse_args()

    if not args.src.exists():
        args.src.mkdir(parents=True, exist_ok=True)
        print(f"Created source folder: {args.src}")
        print("Drop generated images named 01.png .. 48.png here and re-run.")
        return 0

    matched = 0
    missing: list[int] = []
    for spec in SPECS:
        src_path = find_source(args.src, spec.num)
        if not src_path:
            missing.append(spec.num)
            continue
        matched += 1
        print(f"[{spec.num:02d}] ({spec.group}) {spec.slug} <- {src_path.name}")
        for line in process_spec(spec, src_path, args.dry_run):
            print(line)

    print(f"\nDone: {matched}/{len(SPECS)} images processed" + (" (dry-run)" if args.dry_run else "") + ".")
    if missing:
        print(f"Pending ({len(missing)}): " + ", ".join(f"{n:02d}" for n in missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
