# 自适应 QA/Skill 补全引擎：配置参考

## Required env vars

- `AWS_ACCESS_KEY_ID`: AWS access key id for SigV4.
- `AWS_SECRET_ACCESS_KEY`: AWS secret access key for SigV4.
- `CODE_LOCAL_DIR`: Local code directory used by Claude fallback for context extraction.

## Optional env var

- `AWS_SESSION_TOKEN`: Temporary session token for STS credentials.

## Runtime options

- `--api-doc-file`: API doc path injected into Claude fallback context.
- `--auto-improve-skill`: Ask Claude to output file blocks and auto-write updates to skill files.
- `--skill-dir`: Skill root directory for auto-write target.

## Fallback artifacts

- `skill_improvement_suggestions.md`: Claude analysis and improvement suggestions.
- `skill_update_from_claude.md`: raw structured output used for auto-apply mode.
