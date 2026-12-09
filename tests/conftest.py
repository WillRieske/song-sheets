"""Shared pytest setup: the testmon coverage core and the fail-closed collection checks."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from tests.fitness.fail_closed import FailClosedCollection, unreachable_tests

# pytest-testmon attributes coverage to each test through coverage.py dynamic contexts, which
# the `sysmon` core (coverage's default on Python 3.14) does not support: testmon then links
# most tests to nothing but their own file and misses most affected tests. testmon builds
# Coverage(config_file=False), so only the environment variable reaches it. It must be set
# before the first test; xdist workers inherit it. On 3.12, the version this project pins,
# `ctrace` is already the default: the line is kept so a move to 3.14 cannot silently break
# testmon's test selection.
os.environ.setdefault("COVERAGE_CORE", "ctrace")


def pytest_configure(config: pytest.Config) -> None:
    """Register the hook that fails a skip raised while collecting tests/fitness/.

    A module-level `pytest.skip(allow_module_level=True)` or `pytest.importorskip` never
    produces a test report, so the test-run hook in tests/fitness/conftest.py cannot see it.
    Also abort the run (a usage error) when a fitness test is switched off with `__test__`
    or sits in a file pytest does not collect: those produce no report at all.
    """
    fitness = Path(__file__).resolve().parent / "fitness"
    config.pluginmanager.register(
        FailClosedCollection(fitness, config.rootpath),
        name="fitness-fail-closed-collection",
    )
    # A `__test__` assignment drops tests without a report, so the hooks above never see it.
    unreachable = unreachable_tests(fitness)
    if unreachable:
        raise pytest.UsageError(
            "A fitness test is switched off or never collected, so its rule would go "
            "unchecked with the run green:" + "".join(f"\n  {line}" for line in unreachable)
        )


@pytest.hookimpl(trylast=True)
def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Add the `@group` suffix to the id of each `xdist_group` test, on an xdist worker.

    `--dist loadgroup` sends the tests whose id ends in the same `@group` to one worker; the
    render tests rely on it so that only one of them starts LibreOffice at a time. xdist 3.8
    adds the suffix by setting `item._nodeid`, but pytest 9.2 keeps the id in `item._id`,
    so the suffix is lost and the group's tests spread over every worker. This hook runs after
    xdist's and adds the suffix only where it is still missing, so it does nothing on a pytest
    or xdist version where xdist's own suffix holds.
    """
    if not getattr(config.option, "loadgroup", False):  # set only on a loadgroup worker
        return
    for item in items:
        names = {
            str(mark.args[0] if mark.args else mark.kwargs.get("name", "default"))
            for mark in item.iter_markers("xdist_group")
        }
        if not names:
            continue
        suffix = "@" + "_".join(sorted(names))
        if not item.nodeid.endswith(suffix):
            item._id = type(item._id).parse(item.nodeid + suffix)
        if not item.nodeid.endswith(suffix):
            raise pytest.UsageError(
                f"Could not add {suffix} to the id of {item.nodeid}: this pytest keeps its test "
                "ids somewhere the conftest hook does not set, so the render tests would spread "
                "over every xdist worker and start LibreOffice at the same time."
            )
