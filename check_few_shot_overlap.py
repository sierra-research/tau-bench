#!/usr/bin/env python3
"""Check the shipped few-shot demonstrations for test-split contamination.

With ``--agent-strategy few-shot``, run.py loads demonstrations from
``few_shot_data/Mock*DomainEnv-few_shot.jsonl`` and shows them to the agent
before it attempts tasks from the test split (the default ``task_split``).
A demonstration that works through a test-split task hands the agent a
worked example of a task it is scored on.

This script attributes each demonstration to at most one task, following
the method used to report the problem: compare the content words of the
demonstration's user turns with every task instruction by Jaccard
similarity, and attribute the demonstration to a test task only when

- that test task is the closest match of all tasks in every split,
- no train or dev task is as close, and
- the test task's ``user_id`` appears in the demonstration.

Usage:

    python3 check_few_shot_overlap.py [--repo PATH]

Exit status is 1 when any demonstration is attributed to a test task, so
the check can gate changes to ``few_shot_data/``. Task modules are loaded
with a stubbed ``tau_bench.types`` so the script runs from a bare checkout
without the package's runtime dependencies.
"""

import argparse
import json
import re
import sys
import types as _types
from pathlib import Path

STOPWORDS = set(
    "a an and are as at be been but by can could did do does for from had has "
    "have he her his i if in into is it its me my no not of on or our she so "
    "than that the their them then there these they this to was we were what "
    "when where which who will with would you your".split()
)

WORD_RE = re.compile(r"[a-z0-9]+")


def content_words(text):
    return {w for w in WORD_RE.findall(text.lower()) if w not in STOPWORDS}


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def load_tasks(repo, relpath, varname):
    """Exec a task module with a stub tau_bench.types and return its list."""
    stub = _types.ModuleType("tau_bench.types")

    class _Stub:
        def __init__(self, **kwargs):
            self.__dict__.update(kwargs)

    stub.Task = _Stub
    stub.Action = _Stub
    pkg = _types.ModuleType("tau_bench")
    pkg.__path__ = []
    saved = {k: sys.modules.get(k) for k in ("tau_bench", "tau_bench.types")}
    sys.modules["tau_bench"] = pkg
    sys.modules["tau_bench.types"] = stub
    try:
        source = (repo / relpath).read_text()
        namespace = {}
        exec(compile(source, relpath, "exec"), namespace)
    finally:
        for key, value in saved.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value
    return namespace[varname]


def user_turns(display):
    turns = []
    for chunk in re.split(r"\n(?=(?:user|assistant|tool):)", display):
        if chunk.startswith("user:"):
            turns.append(chunk[len("user:"):])
    return "\n".join(turns)


def attribute(display, splits):
    """Return (split_name, task_index, similarity) of the closest task."""
    demo_words = content_words(user_turns(display))
    best = (None, -1, 0.0)
    best_nontest = 0.0
    for split_name, tasks in splits.items():
        for index, task in enumerate(tasks):
            sim = jaccard(demo_words, content_words(task.instruction))
            if sim > best[2]:
                best = (split_name, index, sim)
            if split_name != "test" and sim > best_nontest:
                best_nontest = sim
    if best[0] != "test":
        return None
    if best[2] <= best_nontest:
        return None
    task = splits["test"][best[1]]
    if task.user_id not in display:
        return None
    return best


DOMAINS = {
    "retail": {
        "few_shot": "few_shot_data/MockRetailDomainEnv-few_shot.jsonl",
        "splits": {
            "test": ("tau_bench/envs/retail/tasks_test.py", "TASKS_TEST"),
            "train": ("tau_bench/envs/retail/tasks_train.py", "TASKS_TRAIN"),
            "dev": ("tau_bench/envs/retail/tasks_dev.py", "TASKS_DEV"),
        },
    },
    "airline": {
        "few_shot": "few_shot_data/MockAirlineDomainEnv-few_shot.jsonl",
        "splits": {
            "test": ("tau_bench/envs/airline/tasks_test.py", "TASKS"),
        },
    },
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", default=".", help="path to the tau-bench checkout")
    args = parser.parse_args()
    repo = Path(args.repo)

    contaminated = 0
    for domain, spec in DOMAINS.items():
        splits = {
            name: load_tasks(repo, relpath, varname)
            for name, (relpath, varname) in spec["splits"].items()
        }
        lines = (repo / spec["few_shot"]).read_text().splitlines()
        hits = []
        for lineno, line in enumerate(lines):
            if not line.strip():
                continue
            display = json.loads(line)["messages_display"]
            hit = attribute(display, splits)
            if hit is not None:
                hits.append((lineno, hit))
        contaminated += len(hits)
        print(
            f"{domain}: {len(lines)} demonstrations, "
            f"{len(hits)} attributed to test-split tasks"
        )
        for lineno, (split, index, sim) in hits:
            print(
                f"  line {lineno + 1}: test task index {index} "
                f"(user_id {splits['test'][index].user_id}), similarity {sim:.2f}"
            )
    if contaminated:
        print(f"FAIL: {contaminated} demonstration(s) match test-split tasks")
        return 1
    print("OK: no demonstration is attributed to a test-split task")
    return 0


if __name__ == "__main__":
    sys.exit(main())
