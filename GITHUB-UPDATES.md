# Automatic updates from private GitHub Releases

Windows x64 and Apple Silicon builds from 0.6.3 support this option. Install the complete package once. Earlier versions cannot discover GitHub releases. Linux updates still use the DEB. The optional GitHub connection is separate from camera monitoring. Starting with 0.6.4, the setup field defaults to [kkidfall/PeopleCounter](https://github.com/kkidfall/PeopleCounter). No token is included. Checks stay off until you connect.

## One-time setup

1. Use a private repository on github.com that you trust to distribute software. Only people you trust to publish executable code should have write access. Restrict it to releases if practical.
2. Use an existing fine-grained GitHub personal access token scoped to just that repository with read-only Contents and Metadata access. It must be approved by the organization if approval is required. Never put a token into the app's repository field, a project file or a chat.
3. In **Updates**, enter the repository as **owner/name**, or use the prefilled name. Expand **How to authorize GitHub** to see the exact credential name. Use lowercase for the owner and repository. The prefix is case sensitive. For example, `PeopleCounter:GitHub:kkidfall/peoplecounter`.
   - Windows uses **Credential Manager → Windows Credentials → Generic Credentials**. The Internet or network address is the exact credential name. Use **GitHub** as the username and the existing token as the password.
   - Mac uses a generic password item in the user's login keychain, with that exact item name, **GitHub** as the account and the existing token as the password. If macOS asks, review the keychain access request. Launch the installed .app normally. The project's offline test launcher deliberately blocks external IP.
4. Select **Connect and check**. The app verifies that the repository is private and remembers its numeric ID. It checks again on launch, when the dashboard reloads and every six hours while open. **Check now** checks immediately. **Disconnect** removes the local selection and cached download. It leaves the OS credential intact.

## Release format for the publisher

- Enable [immutable releases](https://docs.github.com/en/code-security/how-tos/secure-your-supply-chain/establish-provenance-and-integrity/prevent-release-changes) before publishing. Use a draft release and a stable tag of the form `vX.Y.Z`, for example `v0.6.4`. Attach files before publishing. The released build must be newer than the installed version.
- Attach the original `PeopleCounter-X.Y.Z-win-x64.exe` with the actual version numbers and/or `PeopleCounter-macOS-arm64.zip`. The Mac app version must equal the tag. Keep each file at or below 512 MiB. GitHub must supply the SHA-256 digest for each uploaded asset. The Windows test kit ZIP, source archives and DEB are not desktop update files.
- Review the release and verify package hashes independently. When authorized to distribute, publish as the latest stable release. No publishing automation runs from the desktop. Preview builds and drafts are excluded.
- Use **Update ready → Install and restart** after stopping all sessions and disabling schedules. Review the native confirmation. The previous version is retained. Count history remains in the per-user data directory. Back it up before upgrading.

## Security and troubleshooting

The dedicated helper uses verified HTTPS to api.github.com for the [repository](https://docs.github.com/en/rest/repos/repos#get-a-repository), [latest release](https://docs.github.com/en/rest/releases/releases#get-the-latest-release) and [asset](https://docs.github.com/en/rest/releases/assets#get-a-release-asset) endpoints. A single asset redirect may go to release-assets.githubusercontent.com, objects.githubusercontent.com or github-releases.githubusercontent.com without the authorization header. GitHub receives normal connection information and authenticated requests. The helper does not send camera data, counts or analytics. The dashboard itself has no GitHub token or download URL.

A GitHub digest confirms the bytes hosted by GitHub. It does not authenticate the software publisher. The private builds lack production publisher signatures. A compromised publisher could distribute malicious software. Restrict repository access, verify the digest independently and use manual installation when trust is uncertain. Sign and verify the installers and release metadata before broader distribution.

Check the exact credential name, expiration, organization permissions, release visibility, immutable flag, file names and disk space if checks fail. If a repository changes owner or ID, verify its new identity independently before disconnecting and reconnecting. A failed check leaves counting available. The local file option remains available with a trusted checksum. Keep platform security checks enabled.
