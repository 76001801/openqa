#!/usr/bin/env python3
"""Call an HTTP API with AWS SigV4 authentication and fallback to Claude Code."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import hmac
import json
import os
import pathlib
import re
import shlex
import shutil
import subprocess
import sys
from typing import Dict, Iterable, Tuple
from urllib import error as urlerror
from urllib import request as urlrequest
from urllib.parse import parse_qsl, quote, urlparse

MAX_CODE_BYTES = 20000
SUGGESTION_FILE = "skill_improvement_suggestions.md"
APPLY_OUTPUT_FILE = "skill_update_from_claude.md"


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hmac_sha256(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _derive_signing_key(secret_key: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _hmac_sha256(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _hmac_sha256(k_date, region)
    k_service = _hmac_sha256(k_region, service)
    return _hmac_sha256(k_service, "aws4_request")


def _canonical_query(url: str) -> str:
    parsed = urlparse(url)
    pairs = parse_qsl(parsed.query, keep_blank_values=True)
    encoded: Iterable[Tuple[str, str]] = (
        (quote(k, safe="-_.~"), quote(v, safe="-_.~")) for k, v in pairs
    )
    return "&".join(f"{k}={v}" for k, v in sorted(encoded))


def _canonical_uri(path: str) -> str:
    if not path:
        return "/"
    return quote(path, safe="/-_.~")


def _build_sigv4_headers(
    url: str,
    method: str,
    service: str,
    region: str,
    body: bytes,
    extra_headers: Dict[str, str],
) -> Dict[str, str]:
    access_key = os.environ.get("AWS_ACCESS_KEY_ID")
    secret_key = os.environ.get("AWS_SECRET_ACCESS_KEY")
    session_token = os.environ.get("AWS_SESSION_TOKEN")

    if not access_key or not secret_key:
        raise RuntimeError("Missing AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY")

    parsed = urlparse(url)
    host = parsed.netloc
    amz_date = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    date_stamp = amz_date[:8]
    payload_hash = _sha256_hex(body)

    normalized_headers = {k.lower(): " ".join(v.strip().split()) for k, v in extra_headers.items()}
    normalized_headers["host"] = host
    normalized_headers["x-amz-date"] = amz_date
    normalized_headers["x-amz-content-sha256"] = payload_hash
    if session_token:
        normalized_headers["x-amz-security-token"] = session_token

    signed_headers = ";".join(sorted(normalized_headers.keys()))
    canonical_headers = "".join(f"{k}:{normalized_headers[k]}\n" for k in sorted(normalized_headers.keys()))

    canonical_request = "\n".join(
        [
            method.upper(),
            _canonical_uri(parsed.path),
            _canonical_query(url),
            canonical_headers,
            signed_headers,
            payload_hash,
        ]
    )

    credential_scope = f"{date_stamp}/{region}/{service}/aws4_request"
    string_to_sign = "\n".join(
        [
            "AWS4-HMAC-SHA256",
            amz_date,
            credential_scope,
            _sha256_hex(canonical_request.encode("utf-8")),
        ]
    )

    signing_key = _derive_signing_key(secret_key, date_stamp, region, service)
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    authorization = (
        "AWS4-HMAC-SHA256 "
        f"Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, "
        f"Signature={signature}"
    )

    out = dict(extra_headers)
    out["Host"] = host
    out["x-amz-date"] = amz_date
    out["x-amz-content-sha256"] = payload_hash
    out["Authorization"] = authorization
    if session_token:
        out["x-amz-security-token"] = session_token
    return out


def _read_code_context(code_dir: str, max_bytes: int = MAX_CODE_BYTES) -> str:
    root = pathlib.Path(code_dir)
    if not root.exists() or not root.is_dir():
        raise RuntimeError(f"CODE_LOCAL_DIR does not exist or is not a directory: {code_dir}")

    chunks = []
    used = 0
    for path in sorted(root.rglob("*")):
        if not path.is_file() or ".git" in path.parts:
            continue
        rel = path.relative_to(root)
        try:
            content = path.read_text(encoding="utf-8")
        except Exception:
            continue
        snippet = f"\n\n### FILE: {rel}\n{content[:1500]}"
        encoded = snippet.encode("utf-8")
        if used + len(encoded) > max_bytes:
            break
        chunks.append(snippet)
        used += len(encoded)
    return "".join(chunks)


def _find_claude_command() -> list[str]:
    if shutil.which("claude"):
        return ["claude", "-p"]
    if shutil.which("claude-code"):
        return ["claude-code"]
    raise RuntimeError("Claude Code CLI not found (expected `claude` or `claude-code` in PATH)")


def _run_claude_prompt(prompt: str) -> str:
    cmd = _find_claude_command() + [prompt]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    output = result.stdout.strip() or result.stderr.strip()
    if result.returncode != 0:
        raise RuntimeError(f"Claude command failed: {shlex.join(cmd)}\n{output}")
    return output


def _load_api_doc(api_doc_file: str | None) -> str:
    if not api_doc_file:
        return ""
    p = pathlib.Path(api_doc_file)
    if not p.exists() or not p.is_file():
        raise RuntimeError(f"api doc file not found: {api_doc_file}")
    return p.read_text(encoding="utf-8")[:8000]


def _apply_claude_skill_updates(skill_dir: pathlib.Path, claude_output: str) -> int:
    pattern = re.compile(r"<<<FILE:(.*?)>>>\n(.*?)\n<<<END_FILE>>>", re.S)
    matches = pattern.findall(claude_output)
    written = 0
    for rel_str, content in matches:
        rel = pathlib.Path(rel_str.strip())
        if rel.is_absolute() or ".." in rel.parts:
            continue
        target = (skill_dir / rel).resolve()
        if skill_dir.resolve() not in target.parents and target != skill_dir.resolve():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content + "\n", encoding="utf-8")
        written += 1
    return written


def _run_claude_fallback(reason: str, api_doc_file: str | None, auto_improve: bool, skill_dir: str) -> None:
    code_dir = os.environ.get("CODE_LOCAL_DIR")
    if not code_dir:
        raise RuntimeError("Missing CODE_LOCAL_DIR")

    code_context = _read_code_context(code_dir)
    api_doc = _load_api_doc(api_doc_file)
    prompt = (
        "API调用失败，请基于代码上下文和API文档分析缺口并输出skill改进建议。\n"
        "输出要求：\n"
        "1) 先总结可用能力与缺口\n"
        "2) 再给出可执行的skill更新项\n"
        f"\n失败原因: {reason}\n"
        f"\nAPI文档(可为空):\n{api_doc}\n"
        f"\n代码上下文:\n{code_context}\n"
    )

    suggestion = _run_claude_prompt(prompt)
    pathlib.Path(SUGGESTION_FILE).write_text(suggestion + "\n", encoding="utf-8")

    if auto_improve:
        apply_prompt = (
            "基于上面的分析，直接生成skill文件更新内容。\n"
            "严格按如下格式输出一个或多个文件块，且不要输出额外解释：\n"
            "<<<FILE:SKILL.md>>>\n...content...\n<<<END_FILE>>>\n"
            "可以包含 references/ 或 scripts/ 下的文件。\n"
            "确保文件路径是相对skill根目录。\n"
            f"\n当前建议:\n{suggestion}\n"
        )
        apply_output = _run_claude_prompt(apply_prompt)
        pathlib.Path(APPLY_OUTPUT_FILE).write_text(apply_output + "\n", encoding="utf-8")
        updated = _apply_claude_skill_updates(pathlib.Path(skill_dir), apply_output)
        print(f"Auto-improve applied files: {updated}", file=sys.stderr)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", required=True)
    parser.add_argument("--service", required=True)
    parser.add_argument("--region", required=True)
    parser.add_argument("--method", default="GET", choices=["GET", "POST", "PUT", "DELETE", "PATCH"])
    parser.add_argument("--json", dest="json_body", default=None, help="JSON string payload")
    parser.add_argument("--header", action="append", default=[], help="Custom header in KEY:VALUE format")
    parser.add_argument("--timeout", type=float, default=20.0)
    parser.add_argument("--api-doc-file", default=None, help="API document file path for Claude fallback context")
    parser.add_argument("--auto-improve-skill", action="store_true", help="Auto-apply Claude-generated skill updates")
    parser.add_argument(
        "--skill-dir",
        default=str(pathlib.Path(__file__).resolve().parents[1]),
        help="Skill root directory used for --auto-improve-skill",
    )
    args = parser.parse_args()

    body = b""
    headers: Dict[str, str] = {}

    for item in args.header:
        if ":" not in item:
            raise ValueError(f"Invalid header format: {item}")
        key, value = item.split(":", 1)
        headers[key.strip()] = value.strip()

    if args.json_body is not None:
        parsed = json.loads(args.json_body)
        body = json.dumps(parsed, separators=(",", ":")).encode("utf-8")
        headers.setdefault("Content-Type", "application/json")

    signed_headers = _build_sigv4_headers(args.url, args.method, args.service, args.region, body, headers)
    req = urlrequest.Request(args.url, data=body if body else None, method=args.method)
    for k, v in signed_headers.items():
        req.add_header(k, v)

    try:
        with urlrequest.urlopen(req, timeout=args.timeout) as resp:
            status = resp.status
            text = resp.read().decode("utf-8", errors="replace")
            print(status)
            print(text)
            if not (200 <= status < 300):
                _run_claude_fallback(
                    f"HTTP {status}: {text[:500]}", args.api_doc_file, args.auto_improve_skill, args.skill_dir
                )
                print(f"Fallback output saved to {SUGGESTION_FILE}", file=sys.stderr)
                return 2
    except urlerror.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace") if hasattr(exc, "read") else str(exc)
        print(exc.code)
        print(err_body)
        _run_claude_fallback(
            f"HTTP {exc.code}: {err_body[:500]}", args.api_doc_file, args.auto_improve_skill, args.skill_dir
        )
        print(f"Fallback output saved to {SUGGESTION_FILE}", file=sys.stderr)
        return 2
    except Exception as exc:
        _run_claude_fallback(f"Request exception: {exc}", args.api_doc_file, args.auto_improve_skill, args.skill_dir)
        print(f"Fallback output saved to {SUGGESTION_FILE}", file=sys.stderr)
        return 3

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
