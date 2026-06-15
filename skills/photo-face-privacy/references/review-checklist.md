# Face Privacy Review Checklist

Use this checklist after running `photo-face-privacy` and before a photo is
published, embedded in a preview, sent externally, or used in a WeChat draft.

## Required Checks

- Confirm the source photos are unchanged.
- Open `00-preview/*.preview.jpg` or `preview-contact-sheet.jpg`.
- Check every recognizable face, including small background faces.
- Check side faces, profile faces, partial faces, children, reflections,
  screens, posters, windows, mirrors, and people near image edges.
- Compare the chosen output level with the preview:
  - `01-blur` for light handling.
  - `02-pixelate` for default article-safe handling.
  - `03-emoji` for clear close-up faces or higher privacy.
- Review `zero-face-images.txt`; zero detected faces still require visual
  confirmation.
- If a face is missed, rerun with a more sensitive preset, use a stronger level,
  or manually edit the image before publishing.

## Status Language

Use clear status words:

```text
verified    preview and output were visually checked; no recognizable face remains untreated.
partial     processing ran, but some photos or edge cases still need review.
blocked     processing or review could not be completed; report the exact error.
unverified  detector output exists, but no visual review has been done yet.
```

Never describe detector-only output as verified.

## Common Commands

```bash
FACE_PRIVACY_SKILL="${CODEX_HOME:-$HOME/.codex}/skills/photo-face-privacy"

"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/photos \
  --recursive \
  --preset wechat-default \
  -o /path/to/face-privacy

"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/photos \
  --recursive \
  --preset high-privacy \
  -o /path/to/face-privacy-high
```
