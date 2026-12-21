# Working on SleepRadioPi-OS

A Buildroot image + Python app for a Pi radio (see README.md). `app/` is the
radio software, `scripts/` the build/release/update tools, `hardware/` the
cases. This repo is PUBLIC: no IP addresses, keys, Wi-Fi details or personal
information in anything committed (`local/` is git-ignored for those).

## Commands

- Tests: `cd app && scripts/test.sh` (all of them; about 1.5 min with `pytest-xdist`
  installed, 3.5 min without). Run them, and start the program for real, before
  any release. While working, `scripts/test.sh quick` runs only the test files
  for what has changed since the last commit (seconds): a guide, not a gate.
- Build the image: `make` (after changing a package, `make sleepradiopi-dirclean` first).
- Try an UNRELEASED change on a radio: `scripts/update.sh <ssh-host>`.
- Release: commit everything, then `scripts/release.sh X.Y.Z --sdcard --notes "..."`.
  It builds from the working tree, so do not edit the repo while it runs, and
  stash any uncommitted `hardware/case` work first (pop it afterwards).
- After a release, radios install the PUBLISHED release through their own
  update API (`POST /api/update/check`, then `/api/update/install`, then poll
  `/api/status` for the version). Do not build a separate image per radio.
  A radio paused when the update is installed comes back paused and silent
  (since 1.9.80); one that was playing comes back playing. Check, don't assume.
  A radio at volume 0 comes back at its default volume (a saved 0 reloads as the
  volume before zero): set it back to 0 afterwards.
- Sound timing on a radio: measure the card (`/proc/asound/card*/pcm*p/sub*/status`
  "delay"), don't trust estimates from write times.

## Rules

- Never chain commit/build/deploy after the tests without checking they passed.
- Ask before anything that makes sound on a radio.
- A radio must work with no Wi-Fi: nothing online may make it fail.
- Keep the READMEs (top level and `app/`) and ROADMAP current in the same
  commit as each feature. The project is "Sleep Radio" in all docs.
- Radio variants (themed radios, a family member's radio) are not committed
  or pushed unless asked.
- A question is not a go-ahead: answer and propose, then wait.
