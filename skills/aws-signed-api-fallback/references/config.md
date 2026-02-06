# Configuration reference

## Required env vars

- `AWS_ACCESS_KEY_ID`: AWS access key id for SigV4.
- `AWS_SECRET_ACCESS_KEY`: AWS secret access key for SigV4.
- `CODE_LOCAL_DIR`: Local code directory used by Claude fallback for context extraction.

## Optional env var

- `AWS_SESSION_TOKEN`: Temporary session token for STS credentials.

## Fallback artifact

When API invocation fails or returns non-2xx, the script writes Claude output to:

- `skill_improvement_suggestions.md`
