# 发布说明

推荐 public repo 名称：

```text
photo-face-privacy-skill
```

发布前：

```bash
./scripts/validate.sh
git status --short
```

创建并推送：

```bash
gh repo create ymzhang10/photo-face-privacy-skill --public --source=. --remote=origin --push
```

发布后检查 README、Actions、`skills/photo-face-privacy/`，确认没有源照片、处理结果、预览图、私有报告、`.env` 或本地档案。
