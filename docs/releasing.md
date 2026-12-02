# Creating a Crosstalk release

GitHub Actions builds the desktop applications and creates a draft GitHub
Release whenever a version tag is pushed. The tag must match the version in
`package.json` exactly.

For release builds, use a clean Python 3.11 environment and install the
cross-platform lock with `python -m pip install --no-deps -r requirements-release.txt`.
Run `python -m pip check` and `npm ci`. Desktop builds, preflight, and Docker
all use this lock. Update the pinned versions deliberately and rerun the
release checks when changing dependencies.

## Before pushing a release tag

1. Run `npm test`, `npm run build`, and `npm run test:smoke` with the release
   dependencies installed. The smoke check starts the packaged backend against
   a loopback Reticulum peer. It verifies that the frontend assets load, the
   profile and Announce endpoint work with propagation disabled, the TCP
   interface receives data, and the Map can match an announce to a live route.
2. Open the local desktop build with a temporary profile. Check that the
   sidebar shows your test identity and LXMF address, try **Announce Now**, and
   verify that **Interfaces** shows real RX traffic and **Map** draws reachable
   nodes. Recheck the feature being released and give the requester a chance to
   try the preview when they asked for one.
3. Push the release commit to `master` and wait for **Release Preflight** to
   pass on that commit before pushing its version tag. Fix any failing check
   and repeat the preflight.

The tag workflow repeats the tests and packaged-backend smoke check on each
desktop platform using the dependencies installed for that build. All desktop
checks and the container build must pass before GitHub creates the draft.

## Build the draft

The inherited `v2.3.0` tag belongs to upstream MeshChat. After updating the
version in `package.json` and committing the release changes, create and push
the matching tag. For example:

```sh
git tag -a v2.3.2 -m "Crosstalk v2.3.2"
git push origin v2.3.2
```

If GitHub does not start **Build and Release** after the tag push, dispatch
that workflow on `master` with the existing tag and the successful **Release
Preflight** run ID. The workflow verifies that the preflight passed on the
tagged commit and builds that commit on every platform.

The release workflow produces clearly named downloads:

- `Crosstalk-vX.Y.Z-macOS-Apple-Silicon.dmg` — Macs with M1/M2/M3/M4 chips
- `Crosstalk-vX.Y.Z-macOS-Intel.dmg` — Intel Macs
- `Crosstalk-vX.Y.Z-Windows-Setup.exe` — Windows installer (recommended)
- `Crosstalk-vX.Y.Z-Windows-Portable.exe` — Windows, no install
- `Crosstalk-vX.Y.Z-Linux.AppImage` — Linux
- `SHA256SUMS.txt`

Each draft release also includes a “Which download should I use?” table in the notes.

It also publishes `amd64` and `arm64` container images to GitHub Container
Registry. Once the workflow is green, check that the draft has all five
desktop downloads and `SHA256SUMS.txt`, then publish it from **Releases**.

## Signing

The default packages do not use trusted developer certificates. macOS packages
are ad-hoc signed for bundle integrity but are not notarized, and Windows
packages are not Authenticode signed. Gatekeeper and SmartScreen may therefore
warn users before launch. Warning-free distribution requires a Windows
code-signing certificate and an Apple Developer ID certificate plus Apple
notarization. Store all certificates, passwords and notarization credentials in
GitHub Actions secrets—never commit them to this repository.
