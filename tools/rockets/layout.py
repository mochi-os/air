# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# A model's layout (facts.json layout.<kind>) as build.py, check.py and their
# tests read it: every entry's value, its sources dropped. A rocket that is
# another with a section let in behind its warhead (the APKWS, a Hydra 70 with
# its guidance section), or with another warhead, names that one as its
# `base`: it takes the base's layout, each part's own moved to where the part
# now stands, and lays its own over it. A pod that is another's twin (the
# LAU-68, a LAU-131 under a coating) does the same, its parts all staying where
# they are and its lettering its own.
import copy

# the base's stations aft of its warhead, by entry: on the entry itself, or
# under these of its keys
MOTOR = {"band": None, "tube": ("end", "gold", "groove"), "nozzle": ("foot", "groove"), "fins": ("station",), "tape": ("station",)}


def value(entry):
	return entry["value"] if isinstance(entry, dict) and "value" in entry else entry


def plain(entry):
	# An entry with its sources stripped, at every depth: each {"value": ...}
	# its value, each other table its keys' plain values (texts dropped)
	if isinstance(entry, dict):
		if "value" in entry:
			return entry["value"]
		return {k: plain(v) for k, v in entry.items() if not isinstance(v, str)}
	return entry


def moved(entry, amount):
	return [s + amount for s in entry] if isinstance(entry, list) else entry + amount


def joints(facts, kind):
	# Where a rocket's warhead ends and where its motor starts, inches aft of
	# its tip
	spec = facts[kind]
	shoulder = value(spec["fuze"]["length"]) + value(spec["warhead"])
	return shoulder, shoulder + value(spec.get("section", 0.0))


def of(facts, kind):
	# A kind's layout, plain
	own = copy.deepcopy(plain(facts["layout"][kind]))
	if "base" not in own:
		return own
	base = own["base"]
	out = of(facts, base)
	pod = "tubes" in out
	if not pod:
		(shoulder, neck), (section, motor) = joints(facts, base), (round(new - old, 6) for new, old in zip(joints(facts, kind), joints(facts, base)))   # its joints, and how far each moves
		for name, keys in MOTOR.items():
			out[name] = moved(out[name], motor) if keys is None else {**out[name], **{k: moved(out[name][k], motor) for k in keys}}
		for marking in out["stencils"] + out.get("lines", []):
			start = marking["station"][0]
			marking["station"] = moved(marking["station"], motor if start > neck else section if start > shoulder else 0.0)
	for name, entry in own.items():
		out[name] = {**out[name], **entry} if name in ("finishes", "surfaces") else out[name] + entry if name == "stencils" and not pod else entry
	return out
