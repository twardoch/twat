#!/usr/bin/env bash
# this_file: publish-all.sh
# Each repository's publish.sh owns workflow dispatch. Only PyPI confirms delivery.
set -uo pipefail
export GIT_OPTIONAL_LOCKS=0

usage() { echo "Usage: publish-all.sh [--dry-run] vMAJOR.MINOR.PATCH"; }
dry_run=false
if [[ ${1:-} == --help ]]; then usage; exit 0; fi
if [[ ${1:-} == --dry-run ]]; then dry_run=true; shift; fi
if [[ ${2:-} == --dry-run && $# == 2 ]]; then dry_run=true; set -- "$1"; fi
if [[ $# != 1 || ! $1 =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]]; then
    usage >&2
    exit 2
fi
tag=$1
version=${tag#v}
root=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd) || exit 1

# Canary first, then the host and plugins. Tests check required and optional edges.
set -- twat-mcp twat twat-audio twat-cache twat-coding twat-ez twat-font twat-fs \
    twat-hatch twat-labs twat-llm twat-mp twat-os twat-genai twat-image \
    twat-search twat-speech twat-task twat-text twat-video
echo "Plan $tag: $*"
released=
skipped=

check_repo() {
    local branch origin changes
    [[ -e .git && -x publish.sh ]] || { echo "Missing repository or executable publish.sh"; return 1; }
    branch=$(git branch --show-current) || return 1
    head=$(git rev-parse HEAD) || return 1
    origin=$(git rev-parse origin/main) || return 1
    changes=$(git status --porcelain --untracked-files=all) || return 1
    [[ $branch == main ]] || { echo "Expected main, found ${branch:-detached HEAD}"; return 1; }
    [[ -n $head && $head == "$origin" ]] || { echo "HEAD differs from origin/main"; return 1; }
    [[ -z $changes ]] || { echo "Dirty working tree"; return 1; }
    echo "Clean main at origin/main ($head)"
}

# publish.sh dispatches the default branch. The workflow reuses an existing tag.
check_target() {
    local refs sha ref default="" main="" tagged="" peeled=""
    refs=$(git ls-remote --symref origin HEAD refs/heads/main "refs/tags/$tag" "refs/tags/$tag^{}") || return 1
    while read -r sha ref; do
        case "$ref" in
            refs/heads/main) main=$sha ;;
            "refs/tags/$tag") tagged=$sha ;;
            "refs/tags/$tag^{}") peeled=$sha ;;
        esac
        if [[ $sha == ref: ]]; then default=${ref%%[[:space:]]*}; fi
    done <<< "$refs"
    if [[ $default != refs/heads/main || $main != "$head" || ${peeled:-${tagged:-$head}} != "$head" ]]; then
        echo "Release target mismatch: default=${default:-unknown}, main=${main:-missing}, $tag=${peeled:-${tagged:-new}}"
        return 1
    fi
    echo "Release target verified for $tag"
}

# A failed request must never be treated as permission to publish.
fetch() {
    local response timeout=15
    if (( deadline && deadline - SECONDS < timeout )); then
        timeout=$((deadline - SECONDS))
        (( timeout > 0 )) || { echo "PyPI deadline reached"; return 1; }
    fi
    response=$(curl -q -sS --max-time "$timeout" -w '\n%{http_code}' "$1") || return 1
    status=${response##*$'\n'}
    body=${response%$'\n'*}
    case "$status" in
        200|404) return 0 ;;
        *) echo "Unexpected HTTP $status for $1"; return 1 ;;
    esac
}

check_pypi() {
    local status body wheel
    fetch "https://pypi.org/pypi/$package/$version/json" || return 1
    json=$status
    fetch "https://pypi.org/simple/$package/" || return 1
    simple=missing
    wheel=${package//-/_}
    # Both files must be there: half an upload is neither a release nor a reason to upload again.
    if [[ $status == 200 ]]; then
        [[ $body == *">$wheel-$version-"*.whl'<'* ]] && simple=partial
        if [[ $body == *">$wheel-$version.tar.gz<"* || $body == *">$package-$version.tar.gz<"* ]]; then
            [[ $simple == partial ]] && simple=present || simple=partial
        fi
    fi
    echo "$package $version: JSON $json, simple $simple"
}

publish_one() {
    local repo head json simple attempt deadline=0 dispatched=false
    repo="$root/plugins/repos/${package//-/_}"
    if [[ $package == twat ]]; then repo=$root; fi
    cd "$repo" || return 1
    check_repo || return 1
    check_pypi || return 1
    if [[ $json == 404 && $simple == missing ]]; then
        check_target || return 1
        if $dry_run; then echo "Would run ./publish.sh $tag"; return 0; fi
        outcome="Publication unconfirmed"
        ./publish.sh "$tag" || return 1
        dispatched=true
    else
        echo "Skipping dispatch for $package"
        outcome="Already on PyPI, availability unconfirmed"
        if $dry_run; then return 0; fi
    fi

    # Wait at most ten minutes, also bounding polls when sleep returns early.
    deadline=$((SECONDS + 600))
    attempt=0
    while [[ $json != 200 || $simple != present ]]; do
        if (( SECONDS + 10 >= deadline || attempt >= 60 )); then
            echo "Timed out waiting for $package $version on PyPI"
            return 1
        fi
        ((attempt++))
        sleep 10 || return 1
        check_pypi || return 1
    done
    if $dispatched; then
        released="$released $package"
    else
        skipped="$skipped $package"
    fi
}

failed=0
while (( $# )); do
    package=$1
    shift
    echo "=== $package ==="
    outcome="Not dispatched"
    if ! publish_one; then
        failed=1
        echo "$outcome: $package" >&2
        if $dry_run; then continue; fi
        printf 'Released:%s\nAlready available:%s\nNot attempted: %s\n' \
            "${released:- none}" "${skipped:- none}" "${*:-none}" >&2
        exit 1
    fi
done
if ! $dry_run; then echo "Released:${released:- none}. Already available:${skipped:- none}."; fi
exit "$failed"
