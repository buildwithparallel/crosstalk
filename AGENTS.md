# Crosstalk

## GitHub pushes and releases

- Before any GitHub push containing code changes, run `npm test`. Review the
  outgoing diff and keep unrelated worktree changes out of the push.
- Before pushing a release candidate, follow [the release checklist](docs/releasing.md).
  With the release dependencies installed, run `npm test`, `npm run build`,
  and `npm run test:smoke`. Fix failures and rerun the checks on the corrected
  candidate before pushing.
- Open the local desktop build in a temporary profile and exercise the change
  being released. Verify that the sidebar shows the identity and LXMF address
  with local propagation disabled, **Announce Now** sends an announce,
  **Interfaces** reports real TCP RX, and **Map** draws reachable nodes. An
  open TCP connection alone is insufficient. When the user asks to test the
  local build before pushing, leave the preview open and wait for their go-ahead.
- After pushing the release commit, wait for **Release Preflight** to pass on
  that exact commit before pushing the matching version tag. Before publishing,
  verify that the tag workflow passed and that the draft contains all five
  desktop downloads and `SHA256SUMS.txt`.
