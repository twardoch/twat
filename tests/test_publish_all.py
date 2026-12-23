# this_file: tests/test_publish_all.py
"""Exercise the release driver and real host publisher with offline doubles."""

import os
import re
import shutil
import subprocess
import tomllib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXTRAS = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["optional-dependencies"]
PLUGINS = EXTRAS.keys() - {"dev", "test", "all"}


def test_release_extras() -> None:
    assert "mcp" in PLUGINS and len(PLUGINS) == 19
    pins = {key: [f"twat-{key}[all]>=3.0.0"] for key in PLUGINS} | {"mcp": ["twat-mcp>=3.0.0"]}
    assert all(EXTRAS.get(key) == pins[key] for key in PLUGINS)
    assert sorted(EXTRAS["all"]) == sorted(EXTRAS[key][0] for key in PLUGINS)


def executable(path: Path, code: str) -> None:
    path.write_text("#!/bin/bash\n" + code)
    path.chmod(0o755)


@pytest.fixture
def release(tmp_path: Path) -> Path:
    if os.name == "nt":
        pytest.skip("publish-all.sh and its doubles need bash and Unix executables")
    root = tmp_path / "twat"
    root.mkdir()
    shutil.copy(ROOT / "publish-all.sh", root)
    for repo in [root, *(root / "plugins/repos" / f"twat_{key}" for key in PLUGINS)]:
        (repo / ".git").mkdir(parents=True)
        shutil.copy(ROOT / "publish.sh", repo)
    executable(tmp_path / "sleep", "exit 0")
    executable(
        tmp_path / "git",
        """
echo "git $*" >> "$LOG"
case "$1" in
    status) [[ $FAIL != dirty ]] || echo '?? untracked'
            [[ $FAIL != git ]] || exit 1 ;;
    branch) echo "${BRANCH:-main}" ;;
    rev-parse) if [[ $FAIL == behind && $* == *origin/main* ]]; then echo old; else echo sha; fi ;;
    ls-remote)
        printf 'ref: refs/heads/%s\\tHEAD\\n' "${DEFAULT:-main}"
        printf '%s\\trefs/heads/main\\n' "${REMOTE:-sha}"
        if [[ $TAGGED ]]; then
            printf 'object\\trefs/tags/v3.0.0\\n%s\\trefs/tags/v3.0.0^{}\\n' "$TAGGED"
        fi ;;
    fetch) ;;
    *) exit 99 ;;
esac
""",
    )
    executable(
        tmp_path / "gh",
        """
case "$*" in
    *nameWithOwner*) echo owner/"${PWD##*/}" ;;
    *defaultBranchRef*) echo main ;;
    "workflow run"*) echo "publish ${PWD##*/} ${!#}" >> "$LOG"
                     [[ $FAIL != "${PWD##*/}" ]] || exit 1 ;;
    "run list"*) ;;
    *) exit 99 ;;
esac
""",
    )
    executable(
        tmp_path / "curl",
        """
url=${!#}
echo "$url" >> "$LOG"
name=${PWD##*/}
case $FAIL in
    curl) exit 7 ;;
    http) echo 503; exit ;;
esac
if [[ $HALF == $name && $url == */simple/* ]]; then
    printf '<a>%s-3.0.0-py3-none-any.whl</a>\\n200' "$name"
elif [[ $EXISTS != $name ]] && ! grep -q "^publish $name " "$LOG"; then
    echo 404
elif [[ $url == "https://pypi.org/pypi/${name//_/-}/3.0.0/json" ]]; then
    if [[ $FAIL == json ]]; then echo 404; else printf '{}\\n200'; fi
elif [[ $url == "https://pypi.org/simple/${name//_/-}/" ]]; then
    echo "<a>$name-3.0.01.tar.gz</a>"
    if [[ $LATE == $name ]] && (( $(grep -c "^$url" "$LOG") < 61 )); then
        echo 200
        exit
    fi
    if [[ $FAIL != simple ]] && { [[ $LATE == $name ]] || grep -q "^$url" "$LOG.previous"; }; then
        [[ $FAIL == sdist ]] || echo "<a>$name-3.0.0.tar.gz</a>"
        [[ $FAIL == wheel ]] || echo "<a>$name-3.0.0-py3-none-any.whl</a>"
    fi
    echo "$url" >> "$LOG.previous"
    echo 200
else
    exit 99
fi
""",
    )
    return root


def run(root: Path, *args: str, **options: str) -> subprocess.CompletedProcess[str]:
    log = root / "log"
    log.touch()
    (root / "log.previous").touch()
    env = {"PATH": f"{root.parent}:/usr/bin:/bin", "LOG": str(log), **options}
    return subprocess.run(
        ["/bin/bash", "publish-all.sh", *args],
        cwd=root,
        env=env,
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )


@pytest.mark.parametrize("args", [(), ("3.0.0",), ("v3.0",), ("v3.0.0rc1",), ("v3.0.0", "extra")])
def test_bad_tag(release: Path, args: tuple[str, ...]) -> None:
    assert run(release, *args).returncode == 2
    assert not (release / "log").read_text()


def test_order_and_visibility(release: Path) -> None:
    result = run(release, "v3.0.0", TAGGED="sha")
    assert result.returncode == 0, result.stderr
    log = (release / "log").read_text()
    order = re.findall(r"^publish (\w+) tag=v3\.0\.0$", log, re.M)
    assert order[:2] == ["twat_mcp", "twat"]
    assert sorted(order) == ["twat", *sorted(f"twat_{key}" for key in PLUGINS)]
    assert log.count("/simple/twat-mcp/") >= 2
    assert log.rindex("/simple/twat-mcp/") < log.index("publish twat ")
    assert not re.search(r"^git (add|commit|push|tag)\b", log, re.M)

    # Standalone host CI has no sibling checkouts. In a release checkout, check every edge.
    repos = ROOT / "plugins/repos"
    if repos.is_dir():
        assert {p.parent.name for p in repos.glob("twat_*/pyproject.toml")} == set(order) - {"twat"}
        for name in sorted(set(order) - {"twat"}):
            project = tomllib.loads((repos / name / "pyproject.toml").read_text())["project"]
            assert project["name"] == name.replace("_", "-")
            deps = project.get("dependencies", []).copy()
            for group in project.get("optional-dependencies", {}).values():
                deps.extend(group)
            for dep in deps:
                sibling = re.split(r"[^\w-]", dep, maxsplit=1)[0].replace("-", "_").lower()
                if sibling.startswith("twat_") and sibling != name:
                    assert order.index(sibling) < order.index(name), (name, dep)


def test_dry_run(release: Path) -> None:
    result = run(release, "--dry-run", "v3.0.0")
    assert result.returncode == 0, result.stderr
    assert "twat-mcp" in result.stdout and "twat-video" in result.stdout and "main" in result.stdout
    log = (release / "log").read_text()
    assert log.count("/json") == 20
    assert "publish " not in log and "fetch" not in log


@pytest.mark.parametrize("failure", ["dirty", "git", "behind", "curl", "http", "branch"])
def test_failed_preflight(release: Path, failure: str) -> None:
    result = run(release, "v3.0.0", FAIL=failure, BRANCH="v3" if failure == "branch" else "main")
    assert result.returncode != 0
    assert "twat-mcp" in result.stderr and "twat-video" in result.stderr
    assert "publish " not in (release / "log").read_text()


@pytest.mark.parametrize("failure", ["simple", "json", "sdist", "wheel", "twat_mcp"])
def test_unconfirmed_canary_stops_release(release: Path, failure: str) -> None:
    result = run(release, "v3.0.0", FAIL=failure)
    assert result.returncode != 0
    assert "twat-mcp" in result.stderr and "twat-video" in result.stderr
    assert (release / "log").read_text().count("publish ") == 1


def test_half_an_upload_is_not_dispatched_again(release: Path) -> None:
    result = run(release, "v3.0.0", HALF="twat_mcp")
    assert result.returncode != 0
    assert "Timed out waiting for twat-mcp" in result.stdout
    assert "publish " not in (release / "log").read_text()


def test_resume_and_partial_failure(release: Path) -> None:
    result = run(release, "v3.0.0", EXISTS="twat_mcp", FAIL="twat_cache")
    assert result.returncode != 0
    assert "twat-mcp" in result.stderr and "twat-audio" in result.stderr and "twat-cache" in result.stderr
    assert "twat-video" in result.stderr
    assert "publish twat_mcp" not in (release / "log").read_text()


def test_dry_run_reports_all_blocked_repos(release: Path) -> None:
    result = run(release, "v3.0.0", "--dry-run", FAIL="dirty")
    assert result.returncode != 0
    assert result.stdout.count("Dirty working tree") == 20
    assert "publish " not in (release / "log").read_text()


def test_last_poll_confirms_version(release: Path) -> None:
    result = run(release, "v3.0.0", LATE="twat_mcp", FAIL="twat")
    assert "Released: twat-mcp" in result.stderr
    assert "Publication unconfirmed: twat" in result.stderr


@pytest.mark.parametrize("env", [{"DEFAULT": "v3"}, {"REMOTE": "new"}, {"TAGGED": "old"}])
def test_wrong_release_target(release: Path, env: dict[str, str]) -> None:
    result = run(release, "v3.0.0", **env)
    assert result.returncode != 0 and "Release target" in result.stdout
    assert "publish " not in (release / "log").read_text()
