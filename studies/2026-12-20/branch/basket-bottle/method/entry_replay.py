"""Training-only self-imitation of loaded first-tread crossings. No state enters the actor at test time."""

import torch


class EntryReplay:
    """Delay selection until the robot and every foot reach the second riser with cargo."""

    def __init__(self, device, seed, capacity=16384, lifetime=24):
        self.capacity = capacity
        self.lifetime = lifetime
        self.generator = torch.Generator(device=device).manual_seed(seed)
        self.pending = []
        self.pool = []
        self.size = 0
        self.new = 0
        self.crossings = 0

    @torch.no_grad()
    def observe(self, features, raw, entry, crossed, terminal):
        # Per-step tensors can be re-used by the simulation. Never retain their mutable storage.
        self.pending.append((features.clone(), raw.clone(), entry.clone(), crossed.clone(), terminal.clone()))

    @torch.no_grad()
    def collect(self, steps=24):
        """Once per rollout, credit up to two earlier rollouts without crossing a reset or an ejection."""
        assert steps <= len(self.pending) <= 3 * steps
        valid, crossed, terminal = [torch.stack([r[i] for r in self.pending]) for i in (2, 3, 4)]
        # Only newly measured crossings may admit samples. A terminal transition belongs to the
        # previous episode and must cut the path including the tick that triggered the reset.
        crossed[:-steps] = False
        crossed &= ~terminal
        tick = torch.arange(len(self.pending), device=valid.device)[:, None]
        horizon = torch.where(terminal | crossed, tick, len(self.pending))
        nearest = horizon.flip(0).cummin(0).values.flip(0)
        success = torch.cat([crossed, torch.zeros_like(crossed[:1])]).gather(0, nearest)
        selected = valid & success & (nearest - tick < 2 * steps)
        self.crossings = int(crossed.sum())
        self.pool = self.pool[-(self.lifetime - 1):] if self.lifetime > 1 else []
        self.new = 0
        if self.crossings:
            t, env = selected.nonzero(as_tuple=True)
            self.new = len(t)
            if self.new:
                x, a = [torch.stack([r[i] for r in self.pending])[t, env] for i in (0, 1)]
                if len(t) > self.capacity:
                    ids = torch.randperm(len(t), device=t.device, generator=self.generator)[:self.capacity]
                    x, a = x[ids], a[ids]
                self.pool.append((x, a.tanh()))
        if not self.new:
            self.pool.append(None)
        self.pending = self.pending[-2 * steps:]
        self.size = sum(len(row[0]) for row in self.pool if row is not None)
        while self.size > self.capacity:
            row = self.pool.pop(0)
            if row is not None:
                self.size -= len(row[0])
        self.samples = None

    def imitation(self, policy, std):
        """Draw a separate supervised minibatch. Replayed actions never enter PPO ratios or GAE."""
        if self.size < 32:
            return next(policy.parameters()).new_zeros(())
        if self.samples is None:
            self.samples = tuple(torch.cat(parts) for parts in zip(*(p for p in self.pool if p is not None)))
        inputs, targets = self.samples
        ids = torch.randint(self.size, (256,), device=inputs.device, generator=self.generator)
        predicted, _ = policy(inputs[ids])
        return ((predicted.tanh() - targets[ids]) / std).square().mean()
