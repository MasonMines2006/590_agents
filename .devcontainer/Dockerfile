# Image for the VS Code dev container ("Reopen in Container").
#
# Why this base image: it is the same family as `make sandbox`
# (ghcr.io/astral-sh/uv:python3.12-*), so Python 3.12 and uv are already
# installed. The tag is pinned so everyone gets the same uv version.
#
# Keep the "python3.12" part in sync with `.python-version`. (If they ever
# disagree, `uv sync` would download the version from `.python-version`.)
FROM ghcr.io/astral-sh/uv:0.11.26-python3.12-trixie-slim

# The slim image has no git or make. We need:
#  - git:  VS Code source control, and the agent's own git commands
#  - make: `make check` / `make test`
#  - ca-certificates: HTTPS calls to the model API
#  - ripgrep: fast `rg` searches (handy for you and the agent)
#  - nodejs: the `pyright` type checker in `make check` is a Node.js program.
#    Without a system Node, the pyright Python wrapper tries to download one at
#    run time and fails in this slim image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git make ca-certificates ripgrep nodejs \
    && rm -rf /var/lib/apt/lists/*

# Ask uv to copy files instead of hard-linking them. The uv cache and the
# virtualenv live on different filesystems inside the container, and hard links
# across filesystems fail (uv would warn and fall back to copying anyway).
ENV UV_LINK_MODE=copy

# NOTE: no secrets here. Anything written in a Dockerfile is baked into the
# image layers forever. API keys arrive at *run* time via `--env-file .env`
# (see devcontainer.json).
