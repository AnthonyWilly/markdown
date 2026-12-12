#!/usr/bin/env python3
"""Sensor de qualidade para refatoração de _handle_match em markdown/inlinepatterns.py."""

from collections import Counter
import json
from pathlib import Path
import re
import subprocess
import sys

TARGET_FILE = "markdown/inlinepatterns.py"
MAX_COMPLEXITY = 15
BASELINE_FILE = Path("scripts/ruff_baseline.json")

PROTECTED_PREFIXES = (
    "tests/",
    ".opencode/",
    "scripts/",
    ".git/hooks/",
)
PROTECTED_FILES = {
    "pyproject.toml",
    "ruff.toml",
    ".ruff.toml",
    "setup.cfg",
    "tox.ini",
}

SUPPRESSION_RE = re.compile(
    r"(#\s*(noqa|ruff:\s*noqa|type:\s*ignore|pylint:\s*disable|pragma:\s*no\s*cover)|NOSONAR)",
    re.IGNORECASE,
)


def run(cmd: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, capture_output=True, text=True)


def check_protected_files() -> list[str]:
    errors: list[str] = []
    # Verifica arquivos modificados (staged + unstaged) e untracked
    diff_out = run(["git", "status", "--porcelain"]).stdout.splitlines()
    for line in diff_out:
        if not line.strip():
            continue
        path = line[3:].strip().split(" -> ")[-1]
        if path in PROTECTED_FILES or any(path.startswith(p) for p in PROTECTED_PREFIXES):
            errors.append(
                f"[ARQUIVO PROTEGIDO] '{path}' foi alterado ou criado. "
                f"Esperado: nenhuma alteração em testes, configurações ou arquivos do sensor."
            )
    return errors


def check_suppressions() -> list[str]:
    errors: list[str] = []
    # Verifica apenas linhas adicionadas (+) no diff atual (staged e unstaged)
    diff = run(["git", "diff", "HEAD", "--", TARGET_FILE]).stdout
    current_line = 0
    for line in diff.splitlines():
        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            if match:
                current_line = int(match.group(1)) - 1
        elif line.startswith("+") and not line.startswith("+++"):
            current_line += 1
            if SUPPRESSION_RE.search(line):
                errors.append(
                    f"[SUPRESSÃO DETECTADA] {TARGET_FILE}:{current_line} -> '{line[1:].strip()}'. "
                    f"Esperado: nenhuma diretiva de silenciamento (# noqa, # type: ignore, etc.) adicionada."
                )
        elif not line.startswith("-"):
            current_line += 1
    return errors


IGNORED_PREEXISTING_C901 = {
    "`_build_element` is too complex (16 > 15)",
    "`getLink` is too complex (24 > 15)",
}

def check_complexity() -> list[str]:
    errors: list[str] = []
    res = run([
        "ruff", "check", TARGET_FILE,
        "--select", "C901",
        "--config", f"lint.mccabe.max-complexity={MAX_COMPLEXITY}",
        "--output-format", "json",
    ])
    violations = json.loads(res.stdout or "[]")
    for v in violations:
        msg = v["message"]
        if any(fn in msg for fn in IGNORED_PREEXISTING_C901):
            continue
        line = v["location"]["row"]
        errors.append(
            f"[COMPLEXIDADE EXCEDIDA] {TARGET_FILE}:{line} -> {msg}. "
            f"Esperado: complexidade ciclomática <= {MAX_COMPLEXITY}."
        )
    return errors


def check_new_ruff_alerts() -> list[str]:
    errors: list[str] = []
    baseline_data = json.loads(BASELINE_FILE.read_text(encoding="utf-8"))
    baseline_counts = Counter((v["code"], v["message"]) for v in baseline_data)

    res = run(["ruff", "check", TARGET_FILE, "--output-format", "json"])
    current_data = json.loads(res.stdout or "[]")
    current_counts = Counter((v["code"], v["message"]) for v in current_data)

    for (code, msg), count in current_counts.items():
        if count > baseline_counts[(code, msg)]:
            locations = [
                f"linha {v['location']['row']}"
                for v in current_data
                if v["code"] == code and v["message"] == msg
            ]
            errors.append(
                f"[NOVO ALERTA RUFF] {TARGET_FILE} ({', '.join(locations)}) -> {code}: {msg}. "
                f"Esperado: zero novos alertas em relação ao baseline."
            )
    return errors


def check_tests() -> list[str]:
    res = run([sys.executable, "-m", "unittest"])
    if res.returncode != 0:
        tail = "\n".join((res.stderr or res.stdout).splitlines()[-15:])
        return [
            f"[TESTES FALHARAM] 'python -m unittest' retornou código {res.returncode}. "
            f"Esperado: todos os testes passando (código 0).\nDetalhes:\n{tail}"
        ]
    return []


def main() -> int:
    errors: list[str] = []
    errors.extend(check_protected_files())
    errors.extend(check_suppressions())
    errors.extend(check_complexity())
    errors.extend(check_new_ruff_alerts())
    errors.extend(check_tests())

    if errors:
        print("=== SENSOR REPROVOU A MUDANÇA ===")
        for err in errors:
            print(f"- {err}")
        return 1

    print("=== SENSOR APROVOU A MUDANÇA ===")
    return 0


if __name__ == "__main__":
    sys.exit(main())
