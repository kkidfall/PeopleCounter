# Local preview builds

The development branch is `local/preview`. It has no upstream. Commits and build receipts stay on this computer. A local Git commit is useful for rollback but cannot protect against disk loss. The build command has no publishing step. Hold distribution until the 1.0.0 release review.

## Standard workflow on the build Mac

Use a fresh version number in build_installers.py, the launcher, upgrade tests and quick starts. Keep the previous preview in the upgrade fixtures. Stage any new source files explicitly after reviewing them. The command refuses untracked files, changed binary assets and a different branch. Run in a project with no unrelated tracked edits. After verification it commits **all tracked source changes** on the local preview branch, including staged new files.

```sh
./"Build Local Preview.command"
```

The launcher runs local_build.py with the project Python, cached inputs, NSIS, Node and Apple tools. Its macOS sandbox blocks external IP traffic and permits loopback for the tests. The preview bundle tests use disposable files and the approved public photo. They do not start a real camera. A failed or interrupted build leaves its files available for inspection and does not trigger cleanup. To retry verification on completed packages, use `--resume WINDOWS MAC LINUX` with the three original staging directory names directly under build. A code change affecting the package requires a fresh build.

The script uses the individual packaging commands, verifies package contents, runs the project suites, checks the native Mac archive, exercises offline update fixtures, upgrades a disposable database and tests packaged inference and feed workers. It checks the Windows pipe protocol with simulated sources, interrupts one real file worker, runs accelerated shift and staff simulations and rehearses removal on copies of full packages when two old Mac archives have been extracted. The Windows uninstaller in that rehearsal is a placeholder. The crash test intentionally exits a separate simulation process mid-transaction. All data is temporary. The standalone platform scripts are low-level partial builds. They do not checkpoint or trigger deletion. Use the complete command for a new preview.

## Retention

After the local checkpoint, the script records the verified version under `build/.retention` and automatically retires earlier outputs. It keeps the two highest verified releases, the public version in `build_retention.PUBLIC`, the 0.9.3 benchmark dependency and the newest staging set. Update the public pin only after a release is live. The project launcher needs the current extracted Mac app. History, settings, models, recordings, screenshots, checksums and reports are outside the cleanup list. Older release notes can still reference retired local installers.

Run `.venv-mac-retry/bin/python -B build_retention.py` to preview eligible files. Add `--apply` for a separate cleanup. The two retained verified versions must pass content checks first. The tool accepts only enrolled staging directories and exact package names, skips altered outputs and refuses symlinks. Preserve the receipts. A missing receipt leaves its files unmanaged. The initial migration also saved compressed copies of older packaged source under the ignored `.local/legacy-sources` directory.

Neither command removes Git history, deletes GitHub releases, creates credentials or accesses installed apps outside the project.
