# OpenFOAM version choice: ESI v2606 (decided 2026-12-23)

Package: `openfoam2606-default` + `openfoam2606-dev`, version `2606.0~rc2-1`, from the official
apt repository `https://dl.openfoam.com/repos/deb` (Ubuntu 24.04 "noble").
HiSA: git tag `validated-v2606` (commit f6171c1, 2026-10-29).

Why:
- The HiSA installation guide (https://hisa.gitlab.io/download.html) says it supports OpenCFD v2006 to v2606,
  and the repository has a `validated-v2606` tag.
- v2606 is the newest version with Ubuntu 24.04 packages. v2612 is already tagged in the OpenFOAM git
  repository, but has no noble packages and is outside HiSA's stated range.
- The only noble package of v2606 is labelled `~rc2`. Checked: `src/` and `applications/` in
  `openfoam2606-source_2606.0~rc2-1` are identical to the git release tag `OpenFOAM-v2606`
  (481094f), ignoring generated `lnInclude` folders. So the label is cosmetic for the solver sources.
- Fallback if ever needed: v2512 (`2512.0-2`) with HiSA tag `validated-v2512`.
