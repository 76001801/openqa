---
name: "自适应 QA/Skill 补全引擎"
description: Call HTTP APIs using AWS Signature Version 4 authentication with AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, while using CODE_LOCAL_DIR as local-code context for fallback. Use when a task requires SigV4-signed API calls or when API failures should trigger Claude Code to read local code and generate skill-improvement output.
---

# 自适应 QA/Skill 补全引擎

Use this skill to execute API calls signed by AWS SigV4 and handle API-unavailable cases by asking Claude Code to inspect local code and produce actionable improvements.

## Required configuration

Set these environment variables before running scripts:

- `AWS_ACCESS_KEY_ID`
- `AWS_SECRET_ACCESS_KEY`
- `CODE_LOCAL_DIR`

Optional:

- `AWS_SESSION_TOKEN`

## Workflow

1. Run `scripts/call_api_with_awsv4.py` with endpoint, service, region, and request parameters.
2. The script signs the request with SigV4 and sends the API request.
3. If the API returns non-2xx or request fails, invoke Claude Code fallback.
4. Fallback reads source snippets under `CODE_LOCAL_DIR` and asks Claude to generate skill-improvement suggestions.
5. Review generated suggestions in `skill_improvement_suggestions.md` and apply needed updates.

## Commands

```bash
python3 skills/adaptive-qa-skill-completion-engine/scripts/call_api_with_awsv4.py \
  --url "https://example.execute-api.us-east-1.amazonaws.com/prod/health" \
  --service execute-api \
  --region us-east-1 \
  --method GET
```

JSON body example:

```bash
python3 skills/adaptive-qa-skill-completion-engine/scripts/call_api_with_awsv4.py \
  --url "https://example.execute-api.us-east-1.amazonaws.com/prod/run" \
  --service execute-api \
  --region us-east-1 \
  --method POST \
  --json '{"task":"analyze"}'
```
