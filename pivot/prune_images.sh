#!/usr/bin/env bash
# Remove the per-trial Docker images PIVOT's Harbor runs leave behind.
#
#   pivot/prune_images.sh
#
# Harbor builds one image per trial, named `pivot-<set>-<task>__<id>__env-main`, and
# deletes the trial's container but not its image. This removes ONLY images whose
# repository name starts with `pivot-`. It uses plain `docker rmi` (no -f), which
# refuses an image that a running trial's container still uses, so running trials
# are never touched. Other projects' images (cora-*, postgres, ...) are never listed.
# Most layers are shared with the python base image, so each removal frees only the
# image's own small layer (pytest), a few MB.
set -uo pipefail

IMAGES="$(docker images --format '{{.Repository}}:{{.Tag}}' | grep '^pivot-' || true)"
[ -z "$IMAGES" ] && exit 0
REMOVED=0
for image in $IMAGES; do
  if docker rmi "$image" >/dev/null 2>&1; then REMOVED=$((REMOVED + 1)); fi
done
echo "prune_images: removed $REMOVED pivot-* image(s)" >&2
