"""A crossed, within-cue experiment. Change stop choice or transfer the other stop's restart plan."""

import json
from itertools import combinations

import numpy as np
import torch

import route
from restart_study import STOP, configure as configure
from solve_study import DIMS, FIELDS, Trial
from stone import materials as materials


def pairs(d, root, records):
    source = np.load(root / "states.npz")
    eligible = [
        i for i, r in enumerate(records) if r["arm"] == "bare" and source["mid_valid"][i] and source["upper_valid"][i]
    ][:64]
    assert len(eligible) == 64
    ix = np.repeat(eligible, 8)
    route.locate(d.env, [records[i] for i in ix])
    route.restore(d.env, d.tensor(source["mid"][ix]))
    d.hold(STOP * 64)
    h = d.stops.cpu().numpy()
    selected = []
    for i in list(range(32, 64)) + list(range(32)):
        ok = [j for j in range(i * 8 + 3, i * 8 + 8) if h[j, 0] and h[j, 7] <= 28.01]
        choices = [(a, b) for a, b in combinations(ok, 2) if abs(h[a, 1] - h[b, 1]) <= 0.05]
        if choices:
            selected.append(max(choices, key=lambda ab: (ab[1] - ab[0], -ab[0])))
    print("Matched cues", len(selected), flush=True)
    assert len(selected) >= 16
    choice = np.array(selected[:16]).ravel()
    return dict(
        index=ix[choice],
        lag=choice % 8 * 20,
        origin=np.array([records[ix[k]]["seed"] for k in choice]),
        state=route.state(d.env)[choice].cpu().numpy(),
        initial=d.supported()[1][choice].cpu().numpy(),
        target=d.brake_target[choice].cpu().numpy(),
        braking=h[choice],
        all_brakes=h.reshape(64, 8, -1),
        eligible=np.array(len(selected)),
    )


def search(d, bank, records, rng):
    # Same innovations for both ends of each pair. Six rounds, sixteen samples per hold, four elites.
    mu = np.zeros((32, DIMS))
    spread = np.ones_like(mu)
    best = np.full(32, -np.inf)
    plan = mu.copy()
    trace = []
    elite = None
    for it in range(6):
        eps = rng.normal(size=(16, 16, DIMS))
        knots = eps[:, :, 3:].reshape(16, 16, 5, 4)
        for j in range(1, 5):
            knots[:, :, j] = 0.55 * knots[:, :, j - 1] + 0.835 * knots[:, :, j]
        pop = mu[:, None] + spread[:, None] * np.repeat(eps, 2, axis=0)
        pop[:, 0] = mu
        if elite is not None:
            pop[:, 1:4] = elite[:, :3]
        pop = pop.clip(-2.2, 2.2)
        order = rng.permutation(512)
        d.begin(bank, order // 16, records)
        trial = d.trial(d.tensor(pop.reshape(512, DIMS)[order]), d.zero + 6, 68)
        scores = trial[np.argsort(order), 12].reshape(32, 16)
        win = scores.max(1) > best
        plan[win] = pop[np.arange(32), scores.argmax(1)][win]
        best = np.maximum(best, scores.max(1))
        elite = pop[np.arange(32)[:, None], (-scores).argsort(1)[:, :4]]
        mu = 0.2 * mu + 0.8 * elite.mean(1)
        spread = (0.2 * spread + 0.8 * elite.std(1)).clip(0.15, 1.25)
        trace.append(scores)
        print("Matched round", it + 1, "mean best", best.mean(), flush=True)
    bank.update(params=plan, selection=best, scores=np.stack(trace))


@torch.no_grad()
def proceed(task, vec, runner, actors, root, out, mode):
    m = json.loads((root / "inputs.json").read_text())
    rows = json.loads((root / "course.json").read_text())["result"]["rows"]
    d = Trial(task, vec.unwrapped, actors)
    if m["design"] == "search":
        if "bank" in m:
            bank = dict(np.load(root / "plans.npz"))
            assert "prior" not in bank
            bank["prior"] = bank["params"]
            bank["prior_fit"] = bank["selection"]
        else:
            bank = pairs(d, root, rows)
        search(d, bank, rows, np.random.default_rng(m["first_seed"]))
        np.savez_compressed(out / "plans.npz", **bank)
    else:
        bank = dict(np.load(root / "plans.npz"))
    order = np.random.default_rng(m["first_seed"] + int(m["physics_dt"] * 1e6)).permutation(512)
    stops = order // 16
    plans = order // 32 * 2 + order // 8 % 2
    error = d.begin(bank, stops, rows)
    if "prior" in bank:
        # Compare two search budgets at one hold against one at each. Each rule selects on the short score.
        selected = np.stack([bank["prior"], bank["params"]], axis=1)[stops, order // 8 % 2]
    else:
        selected = bank["params"][plans]
    result = d.trial(d.tensor(selected), d.zero + 6, 350)
    report = result[np.argsort(order)].reshape(16, 2, 2, 8, -1)
    print("Landing successes by stop and plan", report[..., 4].sum((0, 3)), flush=True)
    return dict(
        design="two_searches" if "prior" in bank else "swap",
        fields=FIELDS,
        outcomes=report.tolist(),
        seeds=bank["origin"][::2].tolist(),
        lag=bank["lag"].reshape(16, 2).tolist(),
        selection=bank["selection"].reshape(16, 2).tolist(),
        eligible=int(bank["eligible"]),
        error=error,
        physics_dt=d.env.physics_dt,
        ppo_updates=0,
        deployment_ready=False,
    )
