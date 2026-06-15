---
name: photo-face-privacy
description: "Use this skill when local photos need face privacy processing before publishing, sharing, archiving, or drafting content. It detects faces locally with InsightFace and creates non-destructive blur, pixelate, and emoji-sticker redacted copies with preview images and review reports."
---

# Photo Face Privacy

## Overview

Use this skill whenever photos may contain recognizable faces and need local,
non-destructive privacy handling. It is the canonical implementation for face
privacy work; project-specific workflows, including public content drafts,
should call this skill instead of maintaining their own redaction logic.

The default workflow creates three reviewed output levels:

```text
blur       light visual handling for distant or low-risk faces
pixelate   default article-safe handling for recognizable faces
emoji      strongest cover for clear close-up faces
```

Do not use black boxes as the normal privacy treatment.

## Quick Start

Run the wrapper from this skill:

```bash
FACE_PRIVACY_SKILL="${CODEX_HOME:-$HOME/.codex}/skills/photo-face-privacy"
"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" \
  /absolute/path/to/photos \
  --recursive \
  --preset wechat-default \
  -o /absolute/path/to/output-photo-face-privacy
```

The output directory contains:

```text
00-preview/
01-blur/
02-pixelate/
03-emoji/
face_privacy_report.json
processing_summary.json
source_hashes_before.json
zero-face-images.txt
```

Always inspect `00-preview/*.preview.jpg` before treating the result as
verified. Automatic detection is a helper, not final approval.

## Presets

Use presets instead of hand-tuning values unless the image set needs a specific
adjustment.

```text
general-default   Three-level output for ordinary local photo handling.
wechat-default    Three-level output for article and public-account drafts.
high-privacy      Three-level output with more sensitive detection and wider cover.
soft-publicity    Blur and pixelate output for low-risk publicity photos.
review-only       Detection previews and reports only; no redacted copies.
```

Common examples:

```bash
# Standard article workflow.
"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/images \
  --recursive --preset wechat-default -o /path/to/face-privacy

# Stronger handling for close-up or children-heavy photos.
"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/images \
  --recursive --preset high-privacy -o /path/to/face-privacy-high

# Detection review before deciding output style.
"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/images \
  --recursive --preset review-only -o /path/to/face-review
```

## Adjustable Parameters

The skill supports these routine adjustments:

```text
--levels blur,pixelate,emoji    Select output levels. Use all for all three.
--emoji-style smile|heart|plain Adjust the generated sticker appearance.
--pixel-block-size N            Increase N for coarser mosaic blocks.
--blur-radius N                 Increase N for stronger blur.
--det-pass SIZE:SCORE:EXPAND    Add custom detection passes.
--det-size N                    Compatibility single-pass detection size.
--score-threshold N             Compatibility single-pass confidence threshold.
--expand N                      Compatibility single-pass box expansion.
--layout tiered|flat            Tiered output is default; flat keeps old script shape.
```

Default detection uses multiple local InsightFace detection passes and merges
overlapping boxes. It does not run recognition, identity matching, embeddings,
age, or gender analysis.

## Review Rule

Before publishing, embedding, or sending redacted photos:

1. Open the preview contact sheet or `00-preview/*.preview.jpg`.
2. Check side faces, small background faces, reflections, screens, posters,
   people near image edges, and children.
3. Compare the intended output level against the preview.
4. Confirm originals were not changed.
5. Report the review status honestly as verified, partial, blocked, or
   unverified.

Load `references/review-checklist.md` when a handoff needs explicit review
language or when the photo set is sensitive.

## Environment

The default local virtual environment is:

```text
~/.local/share/photo-face-privacy/.venv
```

If it is missing, restore it with:

```bash
"$FACE_PRIVACY_SKILL/scripts/install_deps.sh"
```

Models are cached by InsightFace under the user's normal InsightFace model
cache. The wrapper reports the exact missing dependency or runtime error instead
of marking privacy work complete.
