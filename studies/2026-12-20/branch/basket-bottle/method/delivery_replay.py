"""Training-only action memory selected by the final state of the moving bottle."""

import torch


class DeliveryReplay:
    """Remember up to 48 entry and 32 braking samples per environment until the episode ends."""

    def __init__(self, n, device, seed):
        self.ids = torch.arange(n, device=device)
        self.cursor = torch.zeros(n, 2, dtype=torch.long, device=device)
        self.memory = torch.zeros(n, 81, 237, device=device)
        self.slots = torch.arange(80, device=device)
        self.examples = self.memory.new_empty(0, 237)
        self.rng = torch.Generator(device=device).manual_seed(seed)
        self.accepted = 0

    @torch.no_grad()
    def observe(self, features, raw, entry, brake):
        # Each region keeps its most recent actions. Slot 80 is a sink for inactive environments.
        index = torch.where(entry, self.cursor[:, 0] % 48,
                            torch.where(brake, 48 + self.cursor[:, 1] % 32, 80))
        self.memory[self.ids, index] = torch.cat((features, raw.tanh()), dim=1)
        self.cursor[:, 0] += entry
        self.cursor[:, 1] += brake & ~entry

    @torch.no_grad()
    def finish(self, done, accepted):
        ids = self.ids[done & accepted & (self.cursor[:, 0] > 0) & (self.cursor[:, 1] > 0)]
        if len(ids):
            count = self.cursor[ids]
            mask = ((self.slots < count[:, :1].clamp_max(48))
                    | ((self.slots >= 48) & (self.slots < 48 + count[:, 1:])))
            samples = self.memory[ids, :80][mask]
            self.examples = torch.cat((self.examples, samples))[-8192:].contiguous()
            self.accepted += len(ids)
        self.cursor[done] = 0

    def imitation(self, policy, std):
        if len(self.examples) < 32:
            return next(policy.parameters()).new_zeros(())
        ids = torch.randint(len(self.examples), (256,), device=self.ids.device, generator=self.rng)
        batch = self.examples[ids]
        mean, _ = policy(batch[:, :225])
        return ((mean.tanh() - batch[:, 225:]) / std).square().mean()
