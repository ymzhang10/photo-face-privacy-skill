# Photo Face Privacy Skill

[English](README.md) | 中文

在照片发布、分享、归档或用于公开内容草稿前，进行本地、非破坏式人脸隐私化处理。这个 skill 会本地检测人脸，并生成预览、模糊、马赛克和贴纸三档副本。

## Skill

- `photo-face-privacy`

## 适合场景

- 本地照片文件夹里可能有人脸。
- 需要生成 `00-preview`、`01-blur`、`02-pixelate`、`03-emoji` 输出。
- 需要保护原图不被修改。
- 需要按普通、公开内容、高隐私、柔和宣传、仅审核等 preset 处理。
- 需要生成检测报告和零人脸图片列表。
- 需要在对外使用前进行人工视觉复核。

## 安装

发布后：

```bash
npx skills add ymzhang10/photo-face-privacy-skill
```

手动安装到 Codex：

```bash
git clone https://github.com/ymzhang10/photo-face-privacy-skill.git
mkdir -p "$HOME/.codex/skills"
cp -R photo-face-privacy-skill/skills/* "$HOME/.codex/skills/"
```

安装本地 Python 依赖：

```bash
"$HOME/.codex/skills/photo-face-privacy/scripts/install_deps.sh"
```

## 快速开始

```bash
FACE_PRIVACY_SKILL="${CODEX_HOME:-$HOME/.codex}/skills/photo-face-privacy"

"$FACE_PRIVACY_SKILL/scripts/run_photo_face_privacy.sh" /path/to/photos \
  --recursive \
  --preset general-default \
  -o /path/to/photo-face-privacy-output
```

## 验证

```bash
./scripts/validate.sh
```

## 安全边界

不要提交源照片、处理输出、预览拼图、私有报告或本地档案。检测结果只是辅助；只有人工查看预览图后，才可以把隐私处理状态说成 verified。
