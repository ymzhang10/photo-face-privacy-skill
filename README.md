# Photo Face Privacy Skill

English | [中文](README.zh.md)

Process local photos non-destructively before publishing, sharing, archiving, or
drafting public content. The skill detects faces locally and creates reviewed
blur, pixelate, and emoji-sticker redacted copies.

## Skill

- `photo-face-privacy`

## What It Helps With

- Detect faces in local photo folders.
- Generate `00-preview`, `01-blur`, `02-pixelate`, and `03-emoji` outputs.
- Keep original photos unchanged.
- Use presets for general, public-content, high-privacy, soft-publicity, or
  review-only workflows.
- Produce review reports and zero-face image lists.
- Require visual review before treating detector output as verified.

## Install

After publishing this repository:

```bash
npx skills add ymzhang10/photo-face-privacy-skill
```

Manual Codex install:

```bash
git clone https://github.com/ymzhang10/photo-face-privacy-skill.git
mkdir -p "$HOME/.codex/skills"
cp -R photo-face-privacy-skill/skills/* "$HOME/.codex/skills/"
```

Install the local Python dependencies:

```bash
"$HOME/.codex/skills/photo-face-privacy/scripts/install_deps.sh"
```

## Quick Start

```bash
FACE_PRIVACY_SKILL="${CODEX_HOME:-$HOME/.codex}/skills/photo-face-privacy"

"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/photos \
  --recursive \
  --preset general-default \
  -o /path/to/photo-face-privacy-output
```

## Validate

```bash
./scripts/validate.sh
```

## Safety

Do not commit source photos, processed outputs, contact sheets, private reports,
or local archives. Detection is only a helper; always inspect preview images
before reporting a privacy result as verified.
