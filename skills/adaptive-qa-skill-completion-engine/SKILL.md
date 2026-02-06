---
name: "自适应 QA/Skill 补全引擎"
description: Execute AWS SigV4 authenticated API calls with configurable AWS_ACCESS_KEY_ID, AWS_SECRET_ACCESS_KEY, and CODE_LOCAL_DIR; use when tasks require signed GET/POST API invocation, API-doc driven testing, or automatic Claude Code based skill refinement when API is unavailable.
---

# 自适应 QA/Skill 补全引擎

执行 AWS SigV4 签名 API 调用；当 API 不可用时，调用 Claude Code 读取 `CODE_LOCAL_DIR` 代码上下文并自动产出/可选落地 skill 更新。

## 必需配置

- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `CODE_LOCAL_DIR`

可选：

- `AWS_SESSION_TOKEN`

## API 文档放置位置

把目标 API 文档放到：

- `skills/adaptive-qa-skill-completion-engine/references/api/`

推荐文件名：

- `skills/adaptive-qa-skill-completion-engine/references/api/openapi.yaml`
- 或 `skills/adaptive-qa-skill-completion-engine/references/api/api.md`

调用脚本时通过 `--api-doc-file` 传入。

## 调用示例

### GET API 示例

```bash
python3 skills/adaptive-qa-skill-completion-engine/scripts/call_api_with_awsv4.py \
  --url "https://example.execute-api.us-east-1.amazonaws.com/prod/health" \
  --service execute-api \
  --region us-east-1 \
  --method GET \
  --api-doc-file skills/adaptive-qa-skill-completion-engine/references/api/api.md
```

### POST API 示例

```bash
python3 skills/adaptive-qa-skill-completion-engine/scripts/call_api_with_awsv4.py \
  --url "https://example.execute-api.us-east-1.amazonaws.com/prod/run" \
  --service execute-api \
  --region us-east-1 \
  --method POST \
  --json '{"task":"analyze"}' \
  --header "x-trace-id:test-001" \
  --api-doc-file skills/adaptive-qa-skill-completion-engine/references/api/openapi.yaml
```

## Claude Code 回退与 skill 补全

当 API 返回非 2xx 或请求异常时，脚本会：

1. 读取 `CODE_LOCAL_DIR` 代码片段。
2. 调用本机 `claude -p`（若不存在则尝试 `claude-code`）。
3. 输出改进建议到 `skill_improvement_suggestions.md`。

如需**自动落地 skill 文件更新**，增加参数：

```bash
--auto-improve-skill
```

自动更新模式会额外：

- 让 Claude 生成结构化文件块。
- 解析并写回 skill 目录（默认当前 skill 根目录，可用 `--skill-dir` 指定）。
- 保存 Claude 原始更新输出到 `skill_update_from_claude.md`。
