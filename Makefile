# Makefile for Mochi apps
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Written by claude/scripts/makefiles.py from one template for every app: change
# the template there and rerun it, rather than editing this file.

APP = $(notdir $(CURDIR))
VERSION = $(shell grep -m1 '"version"' app.json | sed 's/.*"version"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/')
RELEASE = ../../release
# pnpm runs only through the sandbox wrapper in the umbrella repo. A checkout
# without it (CI, which runs pnpm itself) fails here rather than running the
# build's code with the whole home directory.
SAFE_PNPM = $(abspath ../../claude/scripts/safe-pnpm.sh)

.PHONY: all clean vendor wasm release deploy install dev i18n-extract test

all: vendor web/dist/index.html

# The shared Starlark library reaches the app as a symlink into lib/starlark.
# The link is committed, so a fresh checkout has it; this recreates it if it
# was removed or leads elsewhere, and leaves a right one alone, so a build
# writes nothing in lib/, which the build sandbox keeps read-only to it. The release zip materialises it through zip -r.
vendor:
	mkdir -p lib
	test "$$(readlink lib/attachments.star)" = ../../../lib/starlark/attachments.star || ln -sfn ../../../lib/starlark/attachments.star lib/attachments.star

clean:
	rm -rf web/dist

# Only paths made of these characters go in a list of prerequisites. make
# reads a ';' in the expanded list as the start of a recipe, so a file the
# build named `x;command;#.ts` would have make, which runs outside the
# sandbox, run that command; whitespace would split a name. TanStack's $param
# routes are made of them; its (group) routes, such as (errors)/401.tsx, are
# not, and make reads a '(' in a prerequisite as an archive member.
plain = ! -path '*[!A-Za-z0-9._/@+,$$~-]*'
unplain = -path '*[!A-Za-z0-9._/@+,$$~-]*'

# Everything the web build reads: the source and public trees, the shared
# library (its build configuration included), the files at the top of web/
# (index.html, package.json, the vite and tsconfig files) and the workspace
# lockfile. A file left out of the list still rebuilds: when one is newer than
# the build, the list gains FORCE, and never the file's name.
web/dist/index.html: web/src/assets/flight.wasm $(shell LC_ALL=C find web/src web/public ../../lib/web/src -type f $(plain) 2>/dev/null) $(shell LC_ALL=C find web -maxdepth 1 -type f $(plain) 2>/dev/null) $(wildcard ../../pnpm-lock.yaml) $(if $(shell LC_ALL=C find web/src web/public ../../lib/web/src -type f $(unplain) -newer web/dist/index.html -print -quit 2>/dev/null),FORCE)
	bash -c 'cd web && "$(SAFE_PNPM)" run build'

FORCE:

wasm: web/src/assets/flight.wasm

# The flight simulation core, compiled for the browser from the world repo.
# Lands in src/assets so Vite content-hashes it into the bundle (no manual
# cache-bust versions); the build products are gitignored there.
# Its JSON files (the map, the ships and their list) are embedded in it.
# world names the world repo to build it from, so a worktree of this app can
# build against a worktree of the world.
world ?= ../../world
web/src/assets/flight.wasm: $(addprefix $(world)/,$(shell cd $(world) && LC_ALL=C find games/air wasm \( -name '*.go' -o -name '*.json' \) $(plain) 2>/dev/null))
	mkdir -p web/src/assets
	cd $(world) && GOOS=js GOARCH=wasm CGO_ENABLED=0 go build -trimpath -ldflags "-s -w" -o $(CURDIR)/web/src/assets/flight.wasm ./wasm
	cp "$$(go env GOROOT)/lib/wasm/wasm_exec.js" web/src/assets/

# A zip made in the build sandbox, as the umbrella's `make zip` makes it: zip
# follows links, and outside the sandbox one the build left could copy a file
# from anywhere into release/, where the next build reads it. deploy.sh zips a
# checked copy of its own.
release: vendor web/dist/index.html
	@test -d /run/mochi-sandbox || { echo "release: run it in the build sandbox (make -C ../.. zip), or deploy with deploy.sh" >&2; exit 2; }
	rm -f $(RELEASE)/$(APP)_*.zip
	# The head-tracking runtime (tracking-1.0.1, 10 MB of MediaPipe wasm and
	# model) stays out while head tracking is parked: no code can load it, and
	# every server downloads the zip whole. Unparking it removes the exclusion.
	#
	# The build puts the models of what is not released, the ground-attack and
	# anti-ship weapons, in assets/withheld (web/src/lib/withheld.ts), and the
	# client offers them only where they are.
	zip -r $(RELEASE)/$(APP)_$(VERSION).zip app.json *.star lib labels web/dist -x 'web/dist/tracking-1.0.1/*' -x 'web/dist/assets/withheld/*'
	# Tagged by claude/scripts/commit.sh when the version bump is committed:
	# tagging here runs before that commit, so the tag named the one before it.

deploy:
	../../claude/scripts/deploy.sh $(APP)

install:
	bash -c 'cd web && $(SAFE_PNPM) install'

# The dev server runs in the build sandbox, whose network is its own: the
# sandbox forwards PORT from this machine's 127.0.0.2 alone to the sandbox's
# own loopback, 127.0.0.1, where vite listens, held to that port rather than
# moving to the next free one, which nothing would forward. A browser treats
# 127.0.0.2 as a site apart from localhost, so the dev server never receives
# the cookies the dev instances set there, and its pages cannot act on them as
# the user.
PORT ?= 5173
dev:
	@echo "The dev server: http://127.0.0.2:$(PORT)/"
	bash -c 'cd web && BWRAP_PORTS=$(PORT) $(SAFE_PNPM) run dev --host 127.0.0.1 --port $(PORT) --strictPort'

i18n-extract:
	bash -c 'cd web && $(SAFE_PNPM) i18n:extract --clean'

# Integration tests, run against the local dev instances: they drive real HTTP
# and the event pipeline, so they need mochi1 running (and mochi2 for the dual
# flows and scripts).
test:
	python3 ../../claude/scripts/p2p-test.py --app $(APP)
