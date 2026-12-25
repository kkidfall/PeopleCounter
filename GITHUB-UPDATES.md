# Automatic updates from GitHub

Windows x64 and Apple Silicon Mac builds from 0.6.5 check this public feed automatically. For a fresh install or an older version, use the [latest full package](https://github.com/kkidfall/PeopleCounter/releases/latest). To test an update from 0.6.5, launch that version and let it download the newer package. Updates are full downloads, even for small changes. On Linux, install the latest DEB manually.

## Local preview retention from 0.9.13

After a successful Mac replacement, the preview updater keeps the last rollback beside the live app. It may delete older unchanged backups marked by this updater. A Windows per-user installation records its version on normal exit. As new versions are registered, the app keeps the latest previous managed installation and can remove older unchanged managed files, versioned shortcuts and their uninstall entries. Linux uses its distribution package manager.

Earlier unmarked installations and backups, extra files, changed payloads, inaccessible paths and links are left for manual review. Receipts are a safeguard against accidental removal. They cannot authenticate the publisher. Keep independent backups of event data. Retaining an old app does not reverse database upgrades. Windows retirement needs a native rehearsal.

## Using updates

- The desktop app checks [kkidfall/PeopleCounter](https://github.com/kkidfall/PeopleCounter/releases) on launch, when the dashboard reloads and every six hours while open. No setup, GitHub account or token is required. Use **Updates → Check now** to retry immediately.
- When a newer stable version is available, the app downloads it in the background and checks the file before showing **Update ready**. Counting continues. Stop all feeds, disable schedules, back up history and select **Install and restart** when convenient. Review the native confirmation. The previous version is retained. Count history stays in the per-user data directory.
- **Updates → Turn off automatic updates** clears the cached installer and stops future checks, including after a restart. **Enable automatic updates** restores the public feed. **Install from a local file** remains available with an independently trusted SHA-256.
- Launch the installed Mac app normally. The project’s offline test launcher deliberately blocks external IP. A failed check leaves counting available.
- If an older version was connected to this same repository, the new helper checks it anonymously. A saved custom private repository retains its own configuration and OS credential until you switch. To switch, turn automatic updates off and back on. This leaves any old credential in the OS store.

## Release format for the publisher

- Enable [immutable releases](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/establish-provenance-and-integrity/prevent-release-changes) before publishing. Use a draft release and a stable tag of the form `vX.Y.Z`, for example `v0.6.5`. Attach files before publishing. The released build must be newer than the installed version.
- Attach the original `PeopleCounter-X.Y.Z-win-x64.exe` with the actual version numbers and/or `PeopleCounter-macOS-arm64.zip`. The Mac app version must equal the tag. Keep each file at or below 512 MiB. GitHub must supply the SHA-256 digest for each uploaded asset. The Windows test kit ZIP, source archives and DEB are not desktop update files.
- Review the release and verify package hashes independently. When authorized to distribute, publish as the latest stable release. No publishing automation runs from the desktop. Preview builds and drafts are excluded.

## Security and troubleshooting

The dedicated helper uses verified HTTPS to api.github.com for the [repository](https://docs.github.com/en/rest/repos/repos#get-a-repository), [latest release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release) and [asset](https://docs.github.com/en/rest/releases/assets#get-a-release-asset) endpoints. A single asset redirect may go to release-assets.githubusercontent.com, objects.githubusercontent.com or github-releases.githubusercontent.com without the authorization header. The helper checks both the public repository name and numeric ID (1509421883) before accessing the release. GitHub receives normal connection information. Requests to the public feed omit authentication headers. The helper does not send camera data, counts or analytics. The dashboard itself has no GitHub token or download URL.

A GitHub digest confirms the bytes hosted by GitHub. It does not authenticate the software publisher. These test builds lack production publisher signatures. A compromised publisher could distribute malicious software. Restrict repository access, verify the digest independently and use manual installation when trust is uncertain. Sign and verify the installers and release metadata before broader distribution.

If checks fail, check internet access and free space. GitHub can limit requests from a shared network. If the official repository changes owner or ID, checks fail closed. Obtain a new trusted build independently. Keep platform security checks enabled.
