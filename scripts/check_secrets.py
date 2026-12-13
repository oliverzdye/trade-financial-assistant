"""敏感信息扫描：检测代码中疑似硬编码的密钥/令牌，命中则退出码 1。

用法：
    python scripts/check_secrets.py [目标目录]

可在 git pre-commit 钩子中调用：
    python scripts/check_secrets.py  &&  git commit ...（非 0 则阻断）

规则（正则）：
    - sk- 开头长令牌（DeepSeek/OpenAI 风格）
    - AKID 开头（腾讯云 SecretId）
    - 常见敏感赋值：password/token/secret/api_key/passwd = 字面量
    - 排除：.env.example 占位符、README 示例、明确占位符（xxx/your-/example/PLACEHOLDER）
"""
import os
import re
import sys

PATTERNS = [
    (re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"), "疑似 API 密钥（sk-…）"),
    (re.compile(r"\bAKID[0-9A-Za-z]{10,}\b"), "疑似腾讯云 SecretId"),
    (re.compile(r"(?i)(password|passwd|token|secret|api_?key)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
     "疑似硬编码口令/令牌/密钥"),
]

EXCLUDE_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "data", ".idea", ".vscode"}
EXCLUDE_EXT = {".db", ".pyc", ".log", ".png", ".jpg", ".svg", ".ico", ".min.js"}
# 占位符豁免（不视为真实敏感信息）
PLACEHOLDER = re.compile(r"(xxx|your-|example|placeholder|<.*>|TODO|changeme)", re.I)


def _should_skip(path: str) -> bool:
    name = os.path.basename(path)
    if name in (".env.example",):
        return True
    if name.startswith(".env"):
        return False
    _, ext = os.path.splitext(name)
    return ext.lower() in EXCLUDE_EXT


def scan(root: str) -> list[str]:
    hits = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            path = os.path.join(dirpath, fn)
            if _should_skip(path):
                continue
            try:
                with open(path, encoding="utf-8", errors="ignore") as f:
                    for i, line in enumerate(f, 1):
                        for pat, label in PATTERNS:
                            for m in pat.finditer(line):
                                matched = m.group(0)
                                if PLACEHOLDER.search(matched):
                                    continue
                                hits.append(f"{path}:{i}: {label} -> {matched[:40]}…")
            except OSError:
                continue
    return hits


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    hits = scan(root)
    if hits:
        print(f"[check_secrets] 发现 {len(hits)} 处疑似敏感信息（请迁移到环境变量并移除硬编码）：")
        for h in hits:
            print("  " + h)
        sys.exit(1)
    print("[check_secrets] 未发现硬编码敏感信息 ✔")
    sys.exit(0)


if __name__ == "__main__":
    main()
