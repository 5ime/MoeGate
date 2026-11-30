r"""题目配置预检：在靶机真的起来之前，把"必然跑不起来"的配置挑出来。

CTF 容器最常见的两类低级事故，本地 `containers/` 里的样例就都出现了：

1. `RUN sed -i 's|a\|b|g' file` —— Dockerfile 用 dockerfile 先解析 `\\|`，
   不写 `\\|` 会得到 `s|ab|g`，`sed` 报 `unknown option to 's'`，构建直接失败。
2. `ENTRYPOINT ["/docker-entrypoint.sh"]` 但脚本没被 `chmod +x`，
   容器起来就 `exec format error` / `Permission denied`。

这些错误都可以在创建前从文件本身判断出来，没必要等构建跑完、等学生报"打不开"。
预检只产 warning，不阻断（题目写法千奇百怪，误判不该让学生上不了题）。
"""
import logging
import os
import re
from dataclasses import dataclass
from typing import Iterable, List

logger = logging.getLogger(__name__)

# sed 的 s 命令里，Dockerfile 层已经吃掉一次反斜杠，所以 `\|` / `\/` 这类
# "转义分隔符"的写法到 sed 手里会变成普通字符，分割出错。
# 先定位 `s<sep>` 的起始位置，再单独判断这个分隔符本身有没有被转义。
_SED_RE = re.compile(r"\bsed\b[^\n]*?s(?P<sep>\\?[^\sA-Za-z0-9\\])")
_SED_UNESCAPED_SEP_RE = re.compile(r"(?<!\\)[|/]")
# 允许 sed 把表达式写成 `-e '...'`，这里只关心分隔符本身
_ESCAPED_SEP_RE = re.compile(r"\\[|/]")


@dataclass(frozen=True)
class ConfigWarning:
    path: str
    message: str

    def as_text(self) -> str:
        return f"{self.path}: {self.message}"


def _iter_dockerfile_lines(text: str) -> Iterable[str]:
    """把续行合并后再逐条检查（sed 常常写在长 `RUN` 里）。"""
    buffer = ""
    for raw in text.splitlines():
        line = raw.rstrip()
        if line.endswith("\\"):
            buffer += line[:-1] + " "
            continue
        yield buffer + line
        buffer = ""
    if buffer:
        yield buffer


def _has_escaped_sed_separator(line: str) -> bool:
    """`sed 's\\|a\\|b\\|g'` 这种写法在 Dockerfile 里必然失败。

    实际源码里是 `sed -i 's\\|a\\|b\\|g'`（两个反斜杠），Dockerfile 解析后交给
    shell 的是 `s\\|a\\|b\\|g`（一个反斜杠），sed 看到 `\\|` 就当作转义竖线而不是
    分隔符。检测方式：找出 `s<sep>` 的分隔符，如果它在原始文本里前面带反斜杠、
    且整行其他地方也用转义形式出现同一字符，就认定是刻意转义过的。
    """
    if "sed" not in line:
        return False
    for match in _SED_RE.finditer(line):
        sep = match.group("sep")
        if sep.startswith("\\"):
            return True
        if sep not in "|/":
            continue
        if line.count(f"\\{sep}") >= 2:
            return True
    return False


def check_dockerfile(dockerfile_path: str) -> List[ConfigWarning]:
    """静态检查 Dockerfile 里已知会翻车的写法。"""
    warnings: List[ConfigWarning] = []
    try:
        with open(dockerfile_path, "r", encoding="utf-8", errors="replace") as handle:
            text = handle.read()
    except OSError:
        return warnings

    for line in _iter_dockerfile_lines(text):
        if not line.lstrip().upper().startswith("RUN"):
            continue
        if _has_escaped_sed_separator(line):
            warnings.append(ConfigWarning(
                dockerfile_path,
                "RUN 里的 sed 用了被转义的分隔符（如 `s\\|a\\|b\\|g` / `s\\/a\\/b\\/g`）。"
                "Dockerfile 层已经消化一次反斜杠，sed 实际看到的是未转义形式，"
                "通常会报 unknown option to 's'；建议改用 `s#a#b#g` 或写进脚本再执行",
            ))

    # ENTRYPOINT/CMD 指向脚本但没 chmod +x：容器一起来就 Permission denied
    script_entry = re.search(r"^\s*(?:ENTRYPOINT|CMD)\s*\[\s*\"/([^\"]+\.sh)\"", text, re.MULTILINE)
    if script_entry:
        target = script_entry.group(1)
        has_chmod = re.search(rf"chmod\s+[^&|;]*\+?[x7][^&|;]*{re.escape('/' + target)}", text)
        if not has_chmod:
            warnings.append(ConfigWarning(
                dockerfile_path,
                f"ENTRYPOINT 指向 /{target}，但 Dockerfile 里没有对应的 chmod +x，"
                "容器启动会因缺少执行权限失败",
            ))
    return warnings


def _check_compose_volume_paths(compose_path: str) -> List[ConfigWarning]:
    """compose 里 `- ./x:/y` 的源路径不存在时，docker compose 会自动建目录，
    但如果用了绝对路径又是别人机器上的路径，创建后就是一个空的挂载点——
    表现为"页面 404 / 配置没生效"，很难查。这里只提示，不阻断。"""
    warnings: List[ConfigWarning] = []
    try:
        import yaml

        with open(compose_path, "r", encoding="utf-8") as handle:
            content = yaml.safe_load(handle) or {}
    except Exception:
        return warnings

    base = os.path.dirname(os.path.abspath(compose_path))
    for name, service in (content.get("services") or {}).items():
        if not isinstance(service, dict):
            continue
        for entry in service.get("volumes") or []:
            if not isinstance(entry, str) or ":" not in entry:
                continue
            source = entry.split(":", 1)[0].strip()
            if not source or not (source.startswith("/") or source.startswith(".")):
                continue
            resolved = source if os.path.isabs(source) else os.path.normpath(os.path.join(base, source))
            if os.path.isabs(source) and not os.path.exists(resolved):
                warnings.append(ConfigWarning(
                    compose_path,
                    f"service {name} 挂载的宿主机路径不存在: {source}",
                ))
    return warnings


def check_project(compose_or_dockerfile_path: str) -> List[ConfigWarning]:
    """按文件类型选择检查项，返回全部 warning。"""
    path = str(compose_or_dockerfile_path or "")
    if not path:
        return []
    if path.endswith((".yml", ".yaml")):
        return _check_compose_volume_paths(path)
    return check_dockerfile(path)


def log_warnings(warnings: List[ConfigWarning]) -> None:
    for item in warnings:
        logger.warning("题目配置预检: %s", item.as_text())
