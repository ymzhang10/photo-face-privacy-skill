#!/usr/bin/env python3
"""Local face detection and non-destructive privacy redaction.

This script enables only InsightFace's detection module. It does not perform
recognition, identity matching, embedding extraction, age estimation, or gender
estimation.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable, Sequence

import cv2
import numpy as np
import onnxruntime as ort
from insightface.app import FaceAnalysis
from PIL import Image, ImageDraw, ImageFilter, ImageOps


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
LEVELS = ("blur", "pixelate", "emoji")


@dataclass(frozen=True)
class DetectionPass:
    det_size: int
    score_threshold: float
    expand: float


@dataclass
class Detection:
    score: float
    box: list[int]
    expanded_box: list[int]
    pass_config: dict


PRESETS: dict[str, dict[str, object]] = {
    "general-default": {
        "levels": ["blur", "pixelate", "emoji"],
        "passes": [DetectionPass(960, 0.25, 0.8), DetectionPass(1280, 0.15, 0.9)],
        "emoji_style": "smile",
    },
    "wechat-default": {
        "levels": ["blur", "pixelate", "emoji"],
        "passes": [DetectionPass(960, 0.25, 0.8), DetectionPass(1280, 0.15, 0.9)],
        "emoji_style": "smile",
    },
    "high-privacy": {
        "levels": ["blur", "pixelate", "emoji"],
        "passes": [DetectionPass(960, 0.20, 0.9), DetectionPass(1280, 0.12, 1.0)],
        "emoji_style": "smile",
    },
    "soft-publicity": {
        "levels": ["blur", "pixelate"],
        "passes": [DetectionPass(960, 0.28, 0.7)],
        "emoji_style": "plain",
    },
    "review-only": {
        "levels": [],
        "passes": [DetectionPass(960, 0.25, 0.8), DetectionPass(1280, 0.15, 0.9)],
        "emoji_style": "smile",
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Detect faces locally with InsightFace and create preview plus "
            "blur, pixelate, and emoji-sticker redacted copies."
        )
    )
    parser.add_argument("input", type=Path, help="Input image file or directory.")
    parser.add_argument(
        "-o",
        "--output-dir",
        type=Path,
        help="Output directory. Defaults to a sibling timestamped privacy folder.",
    )
    parser.add_argument(
        "--preset",
        choices=sorted(PRESETS),
        default="general-default",
        help="Detection and output preset.",
    )
    parser.add_argument(
        "--levels",
        help="Comma-separated output levels: all, blur, pixelate, emoji, or none.",
    )
    parser.add_argument(
        "--mode",
        choices=["blur", "pixelate", "emoji", "preview-only", "all"],
        help="Compatibility alias for --levels.",
    )
    parser.add_argument(
        "--layout",
        choices=["tiered", "flat"],
        default="tiered",
        help="tiered creates 00-preview/01-blur/02-pixelate/03-emoji; flat keeps old output names.",
    )
    parser.add_argument(
        "--recursive",
        action="store_true",
        help="When input is a directory, process images recursively.",
    )
    parser.add_argument(
        "--det-pass",
        action="append",
        metavar="SIZE:SCORE:EXPAND",
        help="Custom detection pass, e.g. 960:0.25:0.8. May be repeated.",
    )
    parser.add_argument(
        "--det-size",
        type=int,
        help="Compatibility single-pass detection size.",
    )
    parser.add_argument(
        "--score-threshold",
        type=float,
        help="Compatibility single-pass score threshold.",
    )
    parser.add_argument(
        "--expand",
        type=float,
        help="Compatibility single-pass box expansion.",
    )
    parser.add_argument(
        "--provider",
        choices=["cpu", "coreml"],
        default="cpu",
        help="ONNX Runtime provider. CPU is the default and most predictable.",
    )
    parser.add_argument(
        "--pixel-block-size",
        type=int,
        help="Mosaic block size. Larger values produce stronger pixelation.",
    )
    parser.add_argument(
        "--blur-radius",
        type=float,
        help="Gaussian blur radius. Larger values produce stronger blur.",
    )
    parser.add_argument(
        "--emoji-style",
        choices=["smile", "heart", "plain"],
        help="Generated sticker style.",
    )
    parser.add_argument(
        "--jpeg-quality",
        type=int,
        default=95,
        help="JPEG quality for generated outputs.",
    )
    parser.add_argument(
        "--allow-output-inside-source",
        action="store_true",
        help="Allow output under an input directory. Default refuses this to avoid recursive reprocessing.",
    )
    parser.add_argument(
        "--no-contact-sheet",
        action="store_true",
        help="Skip contact sheet generation.",
    )
    return parser.parse_args()


def iter_images(path: Path, recursive: bool) -> Iterable[Path]:
    if path.is_file():
        if path.suffix.lower() in IMAGE_EXTENSIONS:
            yield path
        return

    globber = path.rglob if recursive else path.glob
    for item in sorted(globber("*")):
        if item.is_file() and item.suffix.lower() in IMAGE_EXTENSIONS:
            yield item


def default_output_dir(input_path: Path) -> Path:
    today = datetime.now().strftime("%Y%m%d")
    if input_path.is_dir():
        candidate = input_path.parent / f"{input_path.name}-隐私化-{today}"
    else:
        candidate = input_path.parent / f"{input_path.stem}-隐私化-{today}"
    if not candidate.exists():
        return candidate

    for idx in range(2, 1000):
        next_candidate = candidate.with_name(f"{candidate.name}-{idx}")
        if not next_candidate.exists():
            return next_candidate
    raise RuntimeError(f"Could not create a unique output directory near {candidate}")


def ensure_safe_output(input_path: Path, output_dir: Path, allow_inside_source: bool) -> None:
    if input_path.is_dir():
        try:
            output_dir.relative_to(input_path)
            inside = True
        except ValueError:
            inside = False
        if inside and not allow_inside_source:
            raise ValueError(
                "Output directory is inside the input directory. Use a separate output "
                "folder or pass --allow-output-inside-source only when you are certain "
                "recursive reprocessing will not occur."
            )
        if output_dir == input_path:
            raise ValueError("Output directory must not be the same as the input directory.")
    else:
        if output_dir == input_path:
            raise ValueError("Output directory must not be the input image file.")


def parse_levels(args: argparse.Namespace) -> list[str]:
    preset_levels = list(PRESETS[args.preset]["levels"])  # type: ignore[arg-type]
    raw = args.levels
    if raw is None and args.mode:
        raw = "none" if args.mode == "preview-only" else args.mode
    if raw is None:
        return preset_levels

    normalized = raw.strip().lower()
    if normalized in {"all", "three", "3"}:
        return list(LEVELS)
    if normalized in {"none", "preview", "preview-only", "review-only"}:
        return []

    selected = []
    for part in re.split(r"[,，\s]+", normalized):
        if not part:
            continue
        if part not in LEVELS:
            raise ValueError(f"Unsupported output level: {part}")
        if part not in selected:
            selected.append(part)
    return selected


def parse_detection_pass(text: str) -> DetectionPass:
    parts = text.split(":")
    if len(parts) != 3:
        raise ValueError(f"Invalid --det-pass value: {text}; expected SIZE:SCORE:EXPAND")
    return DetectionPass(
        det_size=int(parts[0]),
        score_threshold=float(parts[1]),
        expand=float(parts[2]),
    )


def resolve_passes(args: argparse.Namespace) -> list[DetectionPass]:
    if args.det_pass:
        return [parse_detection_pass(item) for item in args.det_pass]

    if args.det_size is not None or args.score_threshold is not None or args.expand is not None:
        return [
            DetectionPass(
                det_size=args.det_size or 960,
                score_threshold=args.score_threshold if args.score_threshold is not None else 0.25,
                expand=args.expand if args.expand is not None else 0.8,
            )
        ]

    return list(PRESETS[args.preset]["passes"])  # type: ignore[arg-type]


def source_hash(path: Path) -> dict[str, str | int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            size += len(chunk)
            digest.update(chunk)
    return {"path": str(path), "sha256": digest.hexdigest(), "bytes": size}


def read_image(path: Path) -> tuple[np.ndarray, Image.Image]:
    with Image.open(path) as raw:
        image = ImageOps.exif_transpose(raw).convert("RGB")
    rgb = np.array(image)
    bgr = cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR)
    return bgr, image


def expanded_box(box: Sequence[float], width: int, height: int, expand: float) -> list[int]:
    x1, y1, x2, y2 = [float(v) for v in box[:4]]
    box_w = max(1.0, x2 - x1)
    box_h = max(1.0, y2 - y1)
    pad_x = box_w * expand / 2.0
    pad_y = box_h * expand / 2.0
    return [
        max(0, int(round(x1 - pad_x))),
        max(0, int(round(y1 - pad_y))),
        min(width, int(round(x2 + pad_x))),
        min(height, int(round(y2 + pad_y))),
    ]


def box_area(box: Sequence[int]) -> int:
    return max(0, box[2] - box[0]) * max(0, box[3] - box[1])


def box_iou(a: Sequence[int], b: Sequence[int]) -> float:
    x1 = max(a[0], b[0])
    y1 = max(a[1], b[1])
    x2 = min(a[2], b[2])
    y2 = min(a[3], b[3])
    inter = box_area([x1, y1, x2, y2])
    union = box_area(a) + box_area(b) - inter
    return 0.0 if union <= 0 else inter / union


def union_box(a: Sequence[int], b: Sequence[int]) -> list[int]:
    return [min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])]


def provider_list(provider: str) -> list[str]:
    available = set(ort.get_available_providers())
    if provider == "coreml" and "CoreMLExecutionProvider" in available:
        return ["CoreMLExecutionProvider", "CPUExecutionProvider"]
    if provider == "coreml":
        print(
            "warning: CoreMLExecutionProvider is not available; falling back to CPUExecutionProvider",
            file=sys.stderr,
        )
    return ["CPUExecutionProvider"]


def make_app(provider: str, det_size: int) -> FaceAnalysis:
    providers = provider_list(provider)
    app = FaceAnalysis(
        name="buffalo_l",
        allowed_modules=["detection"],
        providers=providers,
    )
    ctx_id = 0 if providers[0] == "CoreMLExecutionProvider" else -1
    app.prepare(ctx_id=ctx_id, det_size=(det_size, det_size))
    return app


def detect_faces(
    apps: dict[int, FaceAnalysis],
    bgr: np.ndarray,
    width: int,
    height: int,
    passes: Sequence[DetectionPass],
) -> list[Detection]:
    merged: list[Detection] = []

    for pass_config in passes:
        app = apps[pass_config.det_size]
        faces = app.get(bgr)
        for face in sorted(faces, key=lambda item: float(getattr(item, "det_score", 0.0)), reverse=True):
            score = float(getattr(face, "det_score", 0.0))
            if score < pass_config.score_threshold:
                continue
            raw_box = [int(round(float(v))) for v in face.bbox[:4]]
            raw_box = [
                max(0, raw_box[0]),
                max(0, raw_box[1]),
                min(width, raw_box[2]),
                min(height, raw_box[3]),
            ]
            expanded = expanded_box(face.bbox, width, height, pass_config.expand)
            detection = Detection(
                score=score,
                box=raw_box,
                expanded_box=expanded,
                pass_config=asdict(pass_config),
            )

            duplicate = None
            for existing in merged:
                if box_iou(existing.box, detection.box) >= 0.35:
                    duplicate = existing
                    break

            if duplicate is None:
                merged.append(detection)
                continue

            duplicate.expanded_box = union_box(duplicate.expanded_box, detection.expanded_box)
            if detection.score > duplicate.score:
                duplicate.score = detection.score
                duplicate.box = detection.box
                duplicate.pass_config = detection.pass_config

    return sorted(merged, key=lambda item: (item.expanded_box[1], item.expanded_box[0]))


def redact_region(
    image: Image.Image,
    box: Sequence[int],
    level: str,
    pixel_block_size: int | None,
    blur_radius: float | None,
    emoji_style: str,
) -> None:
    x1, y1, x2, y2 = [int(v) for v in box]
    if x2 <= x1 or y2 <= y1:
        return

    region = image.crop((x1, y1, x2, y2))
    width = x2 - x1
    height = y2 - y1

    if level == "pixelate":
        block_size = pixel_block_size or max(24, min(width, height) // 8)
        block_size = max(1, block_size)
        small_w = max(1, width // block_size)
        small_h = max(1, height // block_size)
        region = region.resize((small_w, small_h), Image.Resampling.BILINEAR)
        region = region.resize((width, height), Image.Resampling.NEAREST)
        image.paste(region, (x1, y1, x2, y2))
        return

    if level == "blur":
        radius = blur_radius if blur_radius is not None else max(10.0, min(width, height) / 4.0)
        image.paste(region.filter(ImageFilter.GaussianBlur(radius=radius)), (x1, y1, x2, y2))
        return

    if level == "emoji":
        sticker = make_emoji_sticker(width, height, emoji_style)
        base = image.convert("RGBA")
        base.alpha_composite(sticker, (x1, y1))
        image.paste(base.convert("RGB"))
        return

    raise ValueError(f"Unsupported level: {level}")


def make_emoji_sticker(width: int, height: int, style: str) -> Image.Image:
    size = max(1, min(width, height))
    sticker = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(sticker)
    margin = max(2, int(size * 0.04))
    diameter = max(1, min(width, height) - margin * 2)
    left = (width - diameter) // 2
    top = (height - diameter) // 2
    right = left + diameter
    bottom = top + diameter

    draw.ellipse(
        (left, top, right, bottom),
        fill=(255, 213, 79, 255),
        outline=(245, 164, 32, 255),
        width=max(2, diameter // 24),
    )

    eye_y = top + int(diameter * 0.38)
    left_eye_x = left + int(diameter * 0.36)
    right_eye_x = left + int(diameter * 0.64)

    if style == "heart":
        draw_heart(draw, left_eye_x, eye_y, max(5, diameter // 12))
        draw_heart(draw, right_eye_x, eye_y, max(5, diameter // 12))
    else:
        eye_r = max(2, diameter // 14)
        draw.ellipse((left_eye_x - eye_r, eye_y - eye_r, left_eye_x + eye_r, eye_y + eye_r), fill=(60, 45, 35, 255))
        draw.ellipse((right_eye_x - eye_r, eye_y - eye_r, right_eye_x + eye_r, eye_y + eye_r), fill=(60, 45, 35, 255))

    if style != "plain":
        mouth_box = (
            left + int(diameter * 0.30),
            top + int(diameter * 0.46),
            left + int(diameter * 0.70),
            top + int(diameter * 0.78),
        )
        draw.arc(mouth_box, start=20, end=160, fill=(60, 45, 35, 255), width=max(2, diameter // 22))
    return sticker


def draw_heart(draw: ImageDraw.ImageDraw, cx: int, cy: int, radius: int) -> None:
    color = (231, 76, 60, 255)
    r = max(2, radius // 2)
    draw.ellipse((cx - radius, cy - radius, cx, cy), fill=color)
    draw.ellipse((cx, cy - radius, cx + radius, cy), fill=color)
    draw.polygon([(cx - radius, cy - r), (cx + radius, cy - r), (cx, cy + radius)], fill=color)


def draw_preview(image: Image.Image, detections: Sequence[Detection]) -> Image.Image:
    preview = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
    for idx, item in enumerate(detections, start=1):
        x1, y1, x2, y2 = item.expanded_box
        cv2.rectangle(preview, (x1, y1), (x2, y2), (0, 0, 255), 3)
        label = f"face {idx}: {item.score:.2f}"
        cv2.putText(
            preview,
            label,
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2,
            cv2.LINE_AA,
        )
    rgb = cv2.cvtColor(preview, cv2.COLOR_BGR2RGB)
    return Image.fromarray(rgb)


def safe_name(text: str) -> str:
    cleaned = re.sub(r"[^\w.\-]+", "_", text, flags=re.UNICODE)
    return cleaned.strip("_") or "image"


def output_stem(input_root: Path, image_path: Path) -> str:
    if input_root.is_dir():
        rel = image_path.relative_to(input_root).with_suffix("")
        return safe_name("__".join(rel.parts))
    return safe_name(image_path.stem)


def level_dir(output_dir: Path, level: str) -> Path:
    mapping = {
        "blur": "01-blur",
        "pixelate": "02-pixelate",
        "emoji": "03-emoji",
    }
    return output_dir / mapping[level]


def output_paths(output_dir: Path, layout: str, stem: str, levels: Sequence[str]) -> tuple[Path, dict[str, Path]]:
    if layout == "flat":
        preview = output_dir / f"{stem}.preview.jpg"
        if len(levels) == 1:
            return preview, {levels[0]: output_dir / f"{stem}.redacted.jpg"}
        return preview, {level: output_dir / f"{stem}.{level}.jpg" for level in levels}

    preview = output_dir / "00-preview" / f"{stem}.preview.jpg"
    return preview, {level: level_dir(output_dir, level) / f"{stem}.{level}.jpg" for level in levels}


def save_jpeg(image: Image.Image, path: Path, quality: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, quality=quality, optimize=True)


def process_image(
    apps: dict[int, FaceAnalysis],
    input_root: Path,
    image_path: Path,
    output_dir: Path,
    layout: str,
    levels: Sequence[str],
    passes: Sequence[DetectionPass],
    pixel_block_size: int | None,
    blur_radius: float | None,
    emoji_style: str,
    jpeg_quality: int,
) -> dict[str, object]:
    bgr, image = read_image(image_path)
    height, width = bgr.shape[:2]
    detections = detect_faces(apps, bgr, width, height, passes)
    stem = output_stem(input_root, image_path)
    preview_path, redacted_paths = output_paths(output_dir, layout, stem, levels)

    save_jpeg(draw_preview(image, detections), preview_path, jpeg_quality)

    for level, redacted_path in redacted_paths.items():
        redacted = image.copy()
        for item in detections:
            redact_region(
                redacted,
                item.expanded_box,
                level=level,
                pixel_block_size=pixel_block_size,
                blur_radius=blur_radius,
                emoji_style=emoji_style,
            )
        save_jpeg(redacted, redacted_path, jpeg_quality)

    return {
        "input": str(image_path),
        "preview": str(preview_path),
        "outputs": {level: str(path) for level, path in redacted_paths.items()},
        "face_count": len(detections),
        "detections": [asdict(item) for item in detections],
    }


def make_contact_sheet(paths: Sequence[Path], output_path: Path, title: str) -> None:
    existing = [path for path in paths if path.exists()]
    if not existing:
        return

    max_items = min(48, len(existing))
    thumbs = []
    thumb_w, thumb_h = 260, 210
    label_h = 38
    padding = 12

    for path in existing[:max_items]:
        with Image.open(path) as raw:
            img = ImageOps.exif_transpose(raw).convert("RGB")
        img.thumbnail((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        tile = Image.new("RGB", (thumb_w, thumb_h + label_h), "white")
        tile.paste(img, ((thumb_w - img.width) // 2, 0))
        draw = ImageDraw.Draw(tile)
        label = path.name[:42]
        draw.text((6, thumb_h + 6), label, fill=(30, 30, 30))
        thumbs.append(tile)

    cols = 4 if len(thumbs) >= 4 else max(1, len(thumbs))
    rows = (len(thumbs) + cols - 1) // cols
    sheet_w = cols * thumb_w + (cols + 1) * padding
    sheet_h = rows * (thumb_h + label_h) + (rows + 2) * padding + 28
    sheet = Image.new("RGB", (sheet_w, sheet_h), "white")
    draw = ImageDraw.Draw(sheet)
    draw.text((padding, padding), title, fill=(20, 20, 20))

    y_start = padding + 28
    for idx, thumb in enumerate(thumbs):
        col = idx % cols
        row = idx // cols
        x = padding + col * (thumb_w + padding)
        y = y_start + row * (thumb_h + label_h + padding)
        sheet.paste(thumb, (x, y))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output_path, quality=92, optimize=True)


def write_level_reports(output_dir: Path, layout: str, levels: Sequence[str], report: dict[str, object]) -> None:
    for level in levels:
        level_report = {
            "level": level,
            "image_count": report["image_count"],
            "total_detected_faces_union": report["total_detected_faces_union"],
            "results": [
                {
                    "input": item["input"],
                    "preview": item["preview"],
                    "output": item["outputs"].get(level),
                    "face_count": item["face_count"],
                    "detections": item["detections"],
                }
                for item in report["results"]  # type: ignore[index]
            ],
        }
        if layout == "tiered":
            path = level_dir(output_dir, level) / f"face_privacy_report.{level}.json"
        else:
            path = output_dir / f"face_privacy_report.{level}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(level_report, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    args = parse_args()
    input_path = args.input.expanduser().resolve()
    if not input_path.exists():
        print(f"error: input path does not exist: {input_path}", file=sys.stderr)
        return 2

    output_dir = (args.output_dir.expanduser().resolve() if args.output_dir else default_output_dir(input_path))

    try:
        ensure_safe_output(input_path, output_dir, args.allow_output_inside_source)
        levels = parse_levels(args)
        passes = resolve_passes(args)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    images = [path.resolve() for path in iter_images(input_path, args.recursive)]
    if not images:
        print(f"error: no supported images found under {input_path}", file=sys.stderr)
        return 2

    output_dir.mkdir(parents=True, exist_ok=True)
    input_root = input_path if input_path.is_dir() else input_path.parent

    hashes_before = [source_hash(path) for path in images]
    (output_dir / "source_hashes_before.json").write_text(
        json.dumps(hashes_before, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    unique_det_sizes = sorted({item.det_size for item in passes})
    apps = {det_size: make_app(args.provider, det_size) for det_size in unique_det_sizes}
    emoji_style = args.emoji_style or str(PRESETS[args.preset]["emoji_style"])

    results = []
    for image_path in images:
        result = process_image(
            apps=apps,
            input_root=input_root,
            image_path=image_path,
            output_dir=output_dir,
            layout=args.layout,
            levels=levels,
            passes=passes,
            pixel_block_size=args.pixel_block_size,
            blur_radius=args.blur_radius,
            emoji_style=emoji_style,
            jpeg_quality=args.jpeg_quality,
        )
        results.append(result)
        print(f"{image_path}: {result['face_count']} face(s)")

    hashes_after = [source_hash(path) for path in images]
    changed_sources = [
        before["path"]
        for before, after in zip(hashes_before, hashes_after)
        if before["sha256"] != after["sha256"]
    ]
    zero_face_images = [item["input"] for item in results if int(item["face_count"]) == 0]

    report = {
        "tool": "photo-face-privacy",
        "input": str(input_path),
        "output_dir": str(output_dir),
        "preset": args.preset,
        "levels": list(levels),
        "layout": args.layout,
        "provider": args.provider,
        "detection_passes": [asdict(item) for item in passes],
        "pixel_block_size": args.pixel_block_size,
        "blur_radius": args.blur_radius,
        "emoji_style": emoji_style,
        "image_count": len(results),
        "total_detected_faces_union": sum(int(item["face_count"]) for item in results),
        "zero_face_image_count": len(zero_face_images),
        "source_changed_count": len(changed_sources),
        "source_changed_paths": changed_sources,
        "review_status": "unverified",
        "results": results,
    }

    report_path = output_dir / "face_privacy_report.json"
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {
        "status": "processed_unverified",
        "message": "Processing completed. Visual review of previews is still required.",
        "output_dir": str(output_dir),
        "report": str(report_path),
        "image_count": len(results),
        "total_detected_faces_union": report["total_detected_faces_union"],
        "zero_face_image_count": len(zero_face_images),
        "source_changed_count": len(changed_sources),
    }
    (output_dir / "processing_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (output_dir / "zero-face-images.txt").write_text(
        "\n".join(str(item) for item in zero_face_images) + ("\n" if zero_face_images else ""),
        encoding="utf-8",
    )
    write_level_reports(output_dir, args.layout, levels, report)

    if not args.no_contact_sheet:
        preview_paths = [Path(str(item["preview"])) for item in results]
        make_contact_sheet(preview_paths, output_dir / "preview-contact-sheet.jpg", "photo-face-privacy previews")
        for level in levels:
            level_paths = [Path(str(item["outputs"][level])) for item in results]  # type: ignore[index]
            contact_path = (level_dir(output_dir, level) if args.layout == "tiered" else output_dir) / f"{level}-contact-sheet.jpg"
            make_contact_sheet(level_paths, contact_path, f"photo-face-privacy {level}")

    print(f"output_dir: {output_dir}")
    print(f"report: {report_path}")
    print(f"image_count: {len(results)}")
    print(f"total_detected_faces_union: {report['total_detected_faces_union']}")
    print(f"zero_face_image_count: {len(zero_face_images)}")
    print(f"source_changed_count: {len(changed_sources)}")
    print("review_status: unverified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
