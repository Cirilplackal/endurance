# 003: Proof screenshots are committed under docs/screenshots

Status: accepted, 2026-11-16.

## Context
Pull requests for visible features need proof screenshots (see `AGENTS.md`, Workflow). The
repository is private, and `gh` cannot upload images to a pull request description. Links to
external image hosts would leak screenshots outside the repository and rot.

## Decision
Commit the screenshots in the same branch, under `docs/screenshots/<ticket>-<name>/`, numbered
in the order they are shown, for example `01-globe-with-hotspots.jpg`. The pull request
description links them with relative paths from the branch, one caption per image.

## Consequences
- Screenshots live and die with the code they prove, and are reviewable in the diff.
- Each set adds a few hundred kilobytes to the history. Keep them JPEG at the browser pane size, and
  only the images that prove an acceptance criterion.
- A screenshot taken against stubbed API data says so in its caption.
- `docs/screenshots/` is a subfolder of `docs/`, so it needs no extra top-level folder.
