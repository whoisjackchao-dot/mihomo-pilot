"""凭证与敏感信息扫描器（mihomo-pilot 自带）。

扫描对象：
1. 工作区文件（跳过二进制与虚拟环境/缓存目录）；
2. Git 历史全部提交（``--include-history``）；
3. 远端镜像（``--mirror <url>``，含所有分支与 tag）。

命中 ``secret`` 或 ``private`` 档即非零退出，可直接挂进 CI 与 pre-commit。

设计约束（来自一次真实事故：文档里把真实口令当作"自查关键字"写进了公开仓库）：
- **仓库里的扫描器绝不能内嵌真实凭据**。已知泄露值放在未入库的 ``.secret-blocklist``
  里，由 ``--blocklist`` 指定（默认查找同目录/当前目录的 ``.secret-blocklist``）。
- 所有输出都做掩码，报告本身不含明文。
- ``generic-assignment`` 只认"看起来像字面量"的赋值；代码里的
  ``secret=self.secret``、``os.environ.get(...)`` 不应误报。

用法：
    python tools/secret_scan.py --repo . --include-history
    python tools/secret_scan.py --mirror https://github.com/you/repo.git
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

SKIP_DIRS = {".git", ".pydeps", "__pycache__", ".pytest_cache", "node_modules", "evidence", ".venv", "venv",
             ".mypy_cache", "dist", "build"}
SKIP_SUFFIX = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".zip", ".gz", ".tgz", ".whl", ".pyc", ".so", ".dll",
               ".exe", ".pdf"}

# (规则名, 档位, 正则, 说明)
RULES: list[tuple[str, str, str, str]] = [
    # —— 通用凭据特征 ——
    ("private-key", "secret", r"-----BEGIN (?:RSA |EC |OPENSSH |PGP )?PRIVATE KEY(?: BLOCK)?-----", "私钥块"),
    ("github-token", "secret", r"\bgh[pousr]_[A-Za-z0-9]{36,}\b", "GitHub 经典 PAT"),
    ("github-pat-fine", "secret", r"\bgithub_pat_[A-Za-z0-9_]{20,}\b", "GitHub fine-grained PAT"),
    ("openai-key", "secret", r"\bsk-[A-Za-z0-9]{20,}\b", "OpenAI 风格密钥"),
    ("aws-key", "secret", r"\bAKIA[0-9A-Z]{16}\b", "AWS Access Key"),
    ("slack-token", "secret", r"\bxox[abprs]-[A-Za-z0-9-]{10,}\b", "Slack token"),
    # 只认"引号字面量"或 URL 中的口令，避免把代码里的变量引用算成凭据
    ("literal-password", "secret",
     r"""(?i)\b(?:password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key)\b["']?\s*[:=]\s*["'][^"'\s<>${}]{8,}["']""",
     "疑似硬编码口令字面量"),
    ("url-credentials", "secret", r"[a-zA-Z][a-zA-Z0-9+.-]*://[^\s/:@<>${}]{1,64}:(?!<|\$\{)[^\s/@<>${}]{1,64}@", "URL 内嵌账号口令"),
    ("http-header-auth", "secret", r"(?i)Proxy-Authorization\s*:\s*Basic\s+[A-Za-z0-9+/=]{8,}", "硬编码 Basic 认证头"),
    # —— 隐私 / 内网信息 ——
    ("private-ipv4", "private",
     r"\b(?:10\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])|192\.168)\.\d{1,3}\.\d{1,3}\b",
     "内网地址（示例可接受，需在 SECURITY.md 登记）"),
    ("mac-address", "private", r"\b[0-9a-fA-F]{2}(?:[:-][0-9a-fA-F]{2}){5}\b", "MAC 地址"),
    ("windows-user-path", "private", r"[A-Za-z]:\\\\?Users\\\\?[A-Za-z0-9._-]+", "本机用户目录"),
    # —— 占位符（提示用，不失败）——
    ("placeholder", "placeholder", r"<[A-Z_]*(?:SECRET|PASSWORD|TOKEN|KEY|PASS)[A-Z_]*>", "占位符（应为示例值）"),
]

COMPILED = [(name, level, re.compile(pattern), desc) for name, level, pattern, desc in RULES]
BLOCKLIST_RULE = "known-leaked-value"


def load_blocklist(path: Path | None) -> list[tuple[str, str]]:
    """读取已知泄露值：每行一个，``#`` 开头为注释。返回 [(值, 掩码)]。"""
    if not path or not path.is_file():
        return []
    values = []
    for line in path.read_text(encoding="utf-8").splitlines():
        value = line.strip()
        if not value or value.startswith("#"):
            continue
        values.append((value, _mask(value)))
    return values


def _git(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(["git", *args], cwd=str(cwd), capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} 失败: {proc.stderr.strip()}")
    return proc.stdout


def is_skipped(path: Path) -> bool:
    if any(part in SKIP_DIRS for part in path.parts):
        return True
    return path.suffix.lower() in SKIP_SUFFIX


def _mask(value: str) -> str:
    value = value.strip()
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * (len(value) - 8) + value[-4:]


def scan_text(text: str, where: str, hits: list[dict], blocklist: list[tuple[str, str]]) -> None:
    for lineno, line in enumerate(text.splitlines(), 1):
        for name, level, rx, desc in COMPILED:
            for match in rx.finditer(line):
                hits.append({"file": where, "line": lineno, "rule": name, "level": level,
                             "match": _mask(match.group(0)), "desc": desc,
                             "context": _mask(line.strip())[:160]})
        for value, masked in blocklist:
            if value and value in line:
                hits.append({"file": where, "line": lineno, "rule": BLOCKLIST_RULE, "level": "secret",
                             "match": masked, "desc": "已知曾泄露的凭据值，必须轮换并剔除",
                             "context": _mask(line.strip())[:160]})


def scan_tree(root: Path, hits: list[dict], blocklist: list[tuple[str, str]],
              skip_files: set[str] | None = None, tracked_only: bool = False) -> int:
    count = 0
    tracked = set()
    if tracked_only:
        tracked = {line for line in _git(["ls-files"], root).splitlines() if line}
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            path = Path(dirpath) / name
            rel = path.relative_to(root)
            if is_skipped(rel):
                continue
            if skip_files and str(rel).replace("\\\\", "/") in skip_files:
                continue
            if tracked_only and str(rel).replace("\\\\", "/") not in tracked:
                continue
            try:
                text = path.read_text(encoding="utf-8", errors="strict")
            except (UnicodeDecodeError, OSError):
                continue
            count += 1
            scan_text(text, str(rel), hits, blocklist)
    return count


def scan_history(root: Path, hits: list[dict], blocklist: list[tuple[str, str]]) -> tuple[int, int]:
    commits = _git(["rev-list", "--all"], root).split()
    blobs = 0
    for commit in commits:
        for blob in _git(["ls-tree", "-r", "-z", "--name-only", commit], root).split("\0"):
            if not blob:
                continue
            rel = Path(blob)
            if is_skipped(rel):
                continue
            try:
                text = _git(["show", f"{commit}:{blob}"], root)
            except RuntimeError:
                continue
            blobs += 1
            scan_text(text, f"{commit[:8]}:{blob}", hits, blocklist)
    return len(commits), blobs


def report(hits: list[dict], as_json: bool) -> int:
    secrets = [h for h in hits if h["level"] == "secret"]
    private = [h for h in hits if h["level"] == "private"]
    placeholders = [h for h in hits if h["level"] == "placeholder"]
    if as_json:
        print(json.dumps({"secret": secrets, "private": private, "placeholder": placeholders},
                         ensure_ascii=False, indent=2))
    else:
        print(f"命中：secret {len(secrets)}｜private {len(private)}｜placeholder {len(placeholders)}")
        for level, rows in (("secret", secrets), ("private", private), ("placeholder", placeholders)):
            if not rows:
                continue
            print(f"\n[{level}]")
            for h in rows:
                print(f"  {h['file']}:{h['line']}  {h['rule']}  {h['match']}  —— {h['desc']}")
    return 1 if secrets else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="凭证与敏感信息扫描")
    ap.add_argument("--repo", default=".", help="本地仓库路径")
    ap.add_argument("--mirror", default="", help="远端仓库 URL；给定时克隆镜像并扫描其全部 refs")
    ap.add_argument("--include-history", action="store_true", help="同时扫描全部提交历史")
    ap.add_argument("--blocklist", default="", help="已知泄露值清单（每行一个，未入库）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--fail-on-private", action="store_true", help="内网信息也视为失败")
    ap.add_argument("--quiet-clean", action="store_true", help="干净时不打印统计")
    ap.add_argument("--tracked-only", action="store_true", help="只扫 git 已跟踪文件（CI 用）")
    args = ap.parse_args()

    block_path = Path(args.blocklist) if args.blocklist else Path(".secret-blocklist")
    blocklist = load_blocklist(block_path)
    hits: list[dict] = []
    if args.mirror:
        # 沙箱里的系统临时目录常常不可写（git clone 会失败），允许用 MIHOMO_SCAN_TMP 指定
        base = os.environ.get("MIHOMO_SCAN_TMP") or str(Path.cwd() / ".scan-tmp")
        Path(base).mkdir(parents=True, exist_ok=True)
        tmp = Path(tempfile.mkdtemp(prefix="mihomo-scan-", dir=base))
        target = tmp / "mirror.git"
        try:
            subprocess.run(["git", "clone", "--mirror", args.mirror, str(target)],
                           check=True, capture_output=True, text=True)
            ncommits, nblobs = scan_history(target, hits, blocklist)
            if not args.quiet_clean:
                print(f"镜像扫描：{ncommits} 个提交、{nblobs} 个 blob")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    else:
        root = Path(args.repo).resolve()
        nfiles = scan_tree(root, hits, blocklist,
                           skip_files={Path(block_path).name} if block_path else None,
                           tracked_only=args.tracked_only)
        if args.include_history:
            ncommits, nblobs = scan_history(root, hits, blocklist)
            if not args.quiet_clean:
                print(f"历史扫描：{ncommits} 个提交、{nblobs} 个 blob")
        if not args.quiet_clean:
            print(f"工作区扫描：{nfiles} 个文本文件")
    if blocklist and not args.quiet_clean:
        print(f"已加载 {len(blocklist)} 条已知泄露值做比对（值本身不打印）")
    code = report(hits, args.json)
    if code == 0 and args.fail_on_private:
        code = 1 if any(h["level"] == "private" for h in hits) else 0
    return code


if __name__ == "__main__":
    sys.exit(main())
