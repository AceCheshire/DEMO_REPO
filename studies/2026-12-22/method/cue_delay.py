"""Fit a small switch-time predictor from offline PhysX braking trials. Uses no future information at test time."""

import argparse
import hashlib
import json
from pathlib import Path
import time

import numpy as np
import torch

HOME = Path(__file__).resolve().parent
RUNS = HOME / "runs"


def examples(path, aligned=False):
    spec = json.loads((path / "settings.json").read_text())["spec"]
    payoff = None
    if spec["sudden"] == "test":
        assert len(spec["banks"]) == len(spec["methods"]) == 1 and spec["banks"][0]["screen"] == "grid"
        payoff = np.load(path / "outcomes.npz")
        path = RUNS / spec["banks"][0]["file"]
        spec = json.loads((path / "settings.json").read_text())["spec"]
    grid = np.load(path / "grid.npz")
    options = np.asarray(spec["delays"])
    stop = grid["ready"]
    ids = grid["level"][:, :, 2]
    assert np.all(grid["seed"] == grid["seed"][:, :1])
    assert np.all(grid["cue"] == grid["cue"][:, :1])
    assert np.all(grid["lag"] == options)
    s = grid["cue"][:, 0].astype(np.float32).copy()
    # The direction of gravity, the velocity, and the gait phase all matter.
    s[:, 3:7] *= np.sign(s[:, 6:7])
    x = (s[:, 0] + 0.375) / 0.315
    s[:, 2] -= x * 0.15
    s[:, 0] = np.sin(2 * np.pi * x)
    feature = np.column_stack([s, np.cos(2 * np.pi * x), grid["memory"][:, 0]])
    phi = grid["rpy"]
    pos = grid["state"][:, :, :3]
    # Prefer a hold close to the band that the restart library can use.
    dx = (pos[:, :, 0] - 0.315 * ids - 0.042) / 0.052
    dy = pos[:, :, 1] / 0.074
    yaw = (phi[:, :, 2] - 0.03) / 0.13
    reward = np.exp(-0.5 * (dx**2 + dy**2 + yaw**2))
    if aligned:
        # The second diagonal (FL + RR) must still be able to move.
        # Reward centered footholds, even on a line offset from the center.
        depth = grid["feet"][:, :, :, 0] - 0.315 * (grid["level"] - 1)
        fl = (depth[:, :, 1] - 0.194) / 0.066
        rr = (depth[:, :, 2] - 0.156) / 0.062
        fore = (pos[:, :, 0] - 0.315 * ids - 0.047) / 0.05
        reward = np.exp(-0.5 * (0.8 * fore**2 + 0.5 * fl**2 + 0.5 * rr**2 + 0.6 * yaw**2))
    if payoff is not None:
        keep = stop & (ids >= 3) & (ids <= 11)
        assert np.array_equal(grid["seed"][keep], payoff["seed"])
        assert np.array_equal(grid["lag"][keep], payoff["lag"])
        reward = np.zeros_like(reward)
        reward[keep] = 0.36 * payoff["success"] + 0.64 * payoff["rigorous"]
    target, strength = np.zeros((len(feature), 17)), np.zeros((len(feature), 17))
    mask = np.zeros_like(target)
    target[:, options] = stop
    strength[:, options] = reward
    mask[:, options] = 1
    return dict(x=feature, target=target, quality=strength, mask=mask, seed=grid["seed"][:, 0])


def fit(args):
    torch.set_num_threads(2)
    t0 = time.perf_counter()
    paths = [(RUNS / name).resolve() for name in args.data]
    assert all(path.is_relative_to(RUNS) for path in paths)
    data = [examples(path, getattr(args, "aligned", False)) for path in paths]
    arrays = {name: np.concatenate([it[name] for it in data]) for name in data[0]}
    train = (arrays["seed"] % 5 != 0) if not args.final else np.ones(len(arrays["seed"]), bool)
    evaluate = ~train if not args.final else train
    x = arrays["x"][:, : args.features]
    m = x[train].mean(0)
    s = x[train].std(0).clip(0.001)
    a = torch.tensor(((x - m) / s).clip(-4, 4), dtype=torch.float32)
    y = torch.tensor(arrays["target"] * (1.0 - args.quality * (1.0 - arrays["quality"])), dtype=torch.float32)
    indices = np.flatnonzero(train)
    known = torch.tensor(arrays["mask"], dtype=torch.float32)
    outputs = []
    history = []
    for ix in range(args.copies):
        torch.manual_seed(args.seed + ix)
        layers = [args.features] + list(args.width) + [17]
        model = torch.nn.Sequential()
        for i, (incoming, outgoing) in enumerate(zip(layers, layers[1:])):
            if i:
                model.append(torch.nn.Tanh())
            model.append(torch.nn.Linear(incoming, outgoing))
        opt = torch.optim.AdamW(model.parameters(), lr=0.005, weight_decay=0.025)
        sch = torch.optim.lr_scheduler.CosineAnnealingLR(opt, args.epochs, eta_min=0.0005)
        for step in range(args.epochs):
            model.train()
            for j in torch.as_tensor(indices)[torch.randperm(len(indices))].split(96):
                u = a[j] + args.noise * torch.randn_like(a[j])
                z = model(u)
                loss = torch.nn.functional.binary_cross_entropy_with_logits(z, y[j], weight=known[j])
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
            sch.step()
        model.eval()
        with torch.no_grad():
            outputs.append(model(a).numpy())
        history.append([p.detach().numpy() for p in model.parameters()])
    logits = np.stack(outputs).mean(0)
    index = np.arange(len(logits))[evaluate]
    delay = np.where(arrays["mask"], logits, -1e6).argmax(1)
    hit = arrays["target"][np.arange(len(logits)), delay]
    values = arrays["quality"][np.arange(len(logits)), delay] * hit
    per = []
    cur = 0
    for i, item in enumerate(data):
        n = len(item["x"])
        ix = index[(index >= cur) & (index < cur + n)]
        per.append(
            dict(
                file=args.data[i],
                n=len(ix),
                holds=int(hit[ix].sum()),
                mean_quality=round(float(values[ix].mean()), 4),
                optimal=int(arrays["target"][ix].max(1).sum()),
            )
        )
        cur += n
    params = {f"p{i}": np.stack([h[i] for h in history]) for i in range(len(history[0]))}
    elapsed = time.perf_counter() - t0
    result = dict(
        data=args.data,
        used=int(train.sum()),
        tested=len(index),
        independent_split=not args.final,
        train_percent=round(float(hit[train].mean() * 100), 2),
        percent=round(float(hit[index].mean() * 100), 2),
        test_quality=round(float(values[index].mean()), 4),
        fits_seconds=round(elapsed, 3),
        parameters=int(sum(v.size for v in params.values())),
        breakdown=per,
    )
    print(json.dumps(result, separators=(",", ":")), flush=True)
    if args.output:
        folder = (RUNS / args.output).resolve()
        assert folder.is_relative_to(RUNS)
        folder.mkdir(exist_ok=False)
        np.savez_compressed(folder / "selector.npz", mean=m, scale=s, depth=len(history[0]) // 2, **params)
        result.update(
            sha256=hashlib.sha256((folder / "selector.npz").read_bytes()).hexdigest(),
            source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            settings=vars(args),
            deployment_ready=False,
        )
        (folder / "result.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("data", nargs="+")
    parser.add_argument("--output")
    parser.add_argument("--width", type=int, nargs="*", default=[48])
    parser.add_argument("--features", type=int, choices=[38, 50], default=38)
    parser.add_argument("--epochs", type=int, default=54)
    parser.add_argument("--copies", type=int, default=1)
    parser.add_argument("--quality", type=float, default=0.32)
    parser.add_argument("--noise", type=float, default=0.10)
    parser.add_argument("--seed", type=int, default=46913)
    parser.add_argument("--final", action="store_true")
    parser.add_argument("--aligned", action="store_true")
    fit(parser.parse_args())
