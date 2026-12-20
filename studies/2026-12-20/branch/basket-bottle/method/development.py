"""Single-bottle experiments after update 11,000. Only the training loop uses the extra reward."""


def delivery_credit(motion, before, done):
    """Count each measured rear foothold and each all-foot riser once per episode."""
    import relay

    cmd = motion.cmd
    complete, rear = relay.ascent_levels(cmd)
    ready = cmd.entry_confirmed & ~cmd.body_supported & ~done.flatten().bool()
    loaded = motion.payload.enabled & ~motion.lost
    # Neither sliding the torso past a riser nor reloading the same foot can earn repeat credit.
    progress = 3.0 * (complete - before[0]).clamp(0, 1) + .7 * (rear - before[1]).clamp(0, 2)
    # Keep the existing loss latch. Avoid a discontinuous penalty on the tilt classification threshold.
    upright = motion.last_angle.cos().clamp(0, 1)
    quiet = (1 - motion.last_speed / .30).clamp(0, 1)
    return ready * loaded * progress * (1 + .35 * upright + .15 * quiet)


def development_parent(rows, plan):
    """Retain compatible practice weights without accepting a failed policy for promotion."""
    recent = [r for r in rows if r.get("development") == plan["development"] and r["level"] == 0
              and r["riser"] == plan["riser"] and r["preps"] == plan["preps"]]
    # A long trial can lose the bottle after a short trial would already have ended. Rank actual
    # deliveries first, so early body contacts with the bottle aboard cannot displace them.
    candidates = [r for r in recent if r["switch"] >= 18 and r["peak"] <= 30.5
                  and r["torque"] <= 33.5001 and r["steps"] > 0]
    if not candidates:
        return None
    # Preserve a successful branch. Otherwise continue the latest comparable learner with Adam.
    best = max(candidates, key=lambda r: (r["success"], r["landing"], r["steps"], r["retained"]))
    last = candidates[-1]
    if last["success"] < best["success"] or last["steps"] < .5 * best["steps"]:
        return best
    return last


def stage(folder, mode, plan):
    """Apply the measured mount to both arms. Evaluation keeps the original success test."""
    from pathlib import Path
    import shutil

    assert plan["stage"] == "stair" and 11000 <= plan["spent"] < 12000
    assert plan["project"] == "moveunit" and plan["bottles"] == 1
    assert plan["mount_m"] in (.110, .220) and plan["cargo_contact_m"] in (None, .003)

    def patch(filename, anchor, replacement):
        dest = folder / filename
        source = dest.read_text()
        assert source.count(anchor) == 1
        changed = source.replace(anchor, replacement)
        compile(changed, filename, "exec")
        dest.write_text(changed)

    if plan["mount_m"] == .220:
        patch("cargo.py", "0.035, 0.008, 0.110", "0.035, 0.008, 0.220")
        patch("loads.py", "offset.new_tensor([0., 0., .110])", "offset.new_tensor([0., 0., .220])")
    if plan["cargo_contact_m"] is not None:
        patch("cargo.py", "    prim = shape.GetPrim()", """    prim = shape.GetPrim()
    from pxr import PhysxSchema
    contact = PhysxSchema.PhysxCollisionAPI.Apply(prim)
    contact.CreateContactOffsetAttr(.003)
    contact.CreateRestOffsetAttr(0.)""")
    if mode in ("train", "preflight"):
        shutil.copyfile(Path(__file__), folder / "development.py")
        line = "                obs, rew, done, _ = vec.step(act)"
        patch("learning.py", "import pilot", "from development import delivery_credit\nimport pilot")
        patch("learning.py", line, """                before = relay.ascent_levels(motion.cmd)
""" + line + """
                extra = extra + delivery_credit(motion, before, done)""")
