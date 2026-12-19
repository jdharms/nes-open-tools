"""Regression checks for the optional native difficulty solver."""

import shutil

import numpy as np
import pytest

from golf.difficulty import native_solver, solver
from golf.difficulty.landing import LIE_CLASSES, LandingTable
from golf.difficulty.player import Position


@pytest.fixture(scope="module")
def library(tmp_path_factory) -> str:
    if shutil.which("cargo") is None:
        pytest.skip("native solver requires Cargo")
    return str(native_solver.build(tmp_path_factory.mktemp("difficulty-native")))


@pytest.mark.parametrize("start", [Position(8, 7), Position(7, 8)])
def test_native_screen_preserves_offsets_and_ties(library, start):
    rng = np.random.default_rng(42)
    lie = LIE_CLASSES[0]
    offsets = rng.uniform(-20, 20, size=(512, 8, 2)).astype(np.float32)
    offsets[0] = np.nan
    offsets[1] = [0.5, -0.5]
    offsets[2] = 0
    table = LandingTable({}, {lie: offsets})
    task = solver._Task(solver.TEE, start, "", 2.5)
    aims = np.arange(240, 370, 2) % 256
    values = rng.integers(1, 8, (22, 19)).astype(np.float64) / 3
    usable = rng.random(len(offsets)) > 0.2
    near = np.array([0, 1, 4, 256, 511])
    corrected = rng.uniform(-20, 20, size=(len(near), 2))
    corrected[1] = np.nan
    expected = solver._score_landings(
        table, lie, task, aims, values, usable, near, corrected
    )
    actual = native_solver.score_landings(
        library,
        values,
        start.x,
        start.y,
        task.here,
        aims,
        offsets,
        usable,
        near,
        corrected,
    )
    np.testing.assert_array_equal(actual[0], expected[0])
    np.testing.assert_array_equal(actual[1], expected[1])


def test_native_values_resolve_a_self_loop_and_borrow_outside(library):
    tee, approach, outside = (-1, 0, 0), (0, 2, 0), (0, 3, 0)
    graph = native_solver.ValueGraph(
        library,
        (approach, tee),
        (
            ([(None, 1, 1.0)],),
            ([(tee, 2, 0.5), (approach, 1, 0.25), (outside, 1, 0.25)],),
        ),
        {tee: 0, approach: 0},
    )
    assert graph.outside == [outside]
    assert graph.sweep([3], 10, 1e-9)
    np.testing.assert_array_equal(graph.values, [1.0, 5.0, 3.0])
    assert graph.sweep([1], 10, 1e-9)
    np.testing.assert_array_equal(graph.values, [1.0, 4.0, 1.0])


def test_native_green_scorer_preserves_press_weights_and_aim_errors(library):
    rng = np.random.default_rng(245)
    costs = rng.random((3, 3, 49, 97))
    power = [rng.random((rows, 49)) for rows in (8, 10, 12)]
    for weights in power:
        weights[weights < 0.8] = 0.0
    errors = [(-2, 0.25), (0, 0.5), (2, 0.25)]
    expected = np.full((3, 3, 12, 93), np.inf)
    aimed = np.zeros((3, 3, 49, 93))
    for error, mass in errors:
        aimed += mass * costs[..., 2 + error : 95 + error]
    for speed, weights in enumerate(power):
        expected[:, speed, : len(weights)] = np.einsum(
            "fk,pkj->pfj", weights, aimed[:, speed]
        )
    actual = native_solver.GreenScorer(library, power, errors, 2, 93).score(costs)
    np.testing.assert_array_equal(actual, expected)


def test_native_scatter_terms_keep_rounding_and_reduction(library):
    rng = np.random.default_rng(125)
    values = rng.uniform(1.0, 4.0, (17, 22))
    rows = rng.uniform(-20.0, 20.0, (51, 3))
    rows[0] = [0.5, 0.0, 0.7]
    rows[1, :2] = np.nan
    angles = (np.arange(4)[:, None] * 64 + np.arange(-2, 3)) * 2 * np.pi / 256
    sin, cos = np.sin(angles)[..., None], np.cos(angles)[..., None]
    weights = rng.random((5, 1))
    across, along, mass = rows.T
    x = np.rint(7 + along * sin + across * cos)
    y = np.rint(8 - along * cos + across * sin)
    inside = (x >= 0) & (x < 22) & (y >= 0) & (y < 17)
    terms = np.full(x.shape, 3.5)
    terms[inside] = values[y[inside].astype(int), x[inside].astype(int)]
    expected = (terms * (weights * mass)).sum(axis=(1, 2))
    actual = native_solver.score_scatter(
        library, values, 7, 8, 2.5, rows, (sin, cos), weights
    )
    np.testing.assert_array_equal(actual, expected)
