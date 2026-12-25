# Remote management design

## Local boundary

Only this computer is implemented. The default single-input mode owns one capture. Concurrent mode uses a separate child process per feed. The demo simulates multiple computers in memory. See [the local implementation](MULTI.md). Profiles label local cameras. The loopback dashboard reads session summaries and controls local capture. It never serves pixels, camera URLs, files or arbitrary commands. Do not proxy, tunnel or expose it. Local processes under other accounts can impersonate a browser. Use a trusted single-user machine. SQLite contains location labels, boundaries, timestamps and counts in plaintext under the user's file permissions. There is no automatic retention cutoff.

## Station rehearsal in the 0.9.9 preview

Open **Stations** in the event workspace. The laptop’s card reads the selected event. Snapshot files are local, unencrypted, unverified summaries. They can contain event and device names. Up to twelve imported cards stay in page memory. A snapshot has no command route. The simulation creates two in-memory stations on the same computer. One real second advances one simulated minute. It retains up to 96 interval bars per simulated station. A disconnection freezes the displayed state while simulated counting can continue. Reconnecting refreshes the totals. Commands carry an expected revision and fail on stale or offline state. This tests display and local state changes only.

There are no remote peers, phone sessions, external notifications, new network listeners or authentication in the simulation. The separate service below remains design work. Keep preview disabled and the local dashboard bound to loopback. Treat alerts as local display warnings only.

## Proposed separate control service

1. Keep capture and inference at each station. Add an outbound-only agent connecting over verified TLS to a separately operated control service. Never forward the local HTTP port. Bind each future station identity to an organization, location and device using mutually authenticated TLS with rotation and revocation. Use the OS credential store. No identity, server or credentials exist in this project.
2. The remote browser signs in through an approved identity provider with MFA. Authorize each read and command on the server against the organization and station. Separate viewer, operator and administrator permissions. Use secure, short-lived same-site sessions, CSRF protection, exact origin checks, rate limits and audit records. Require a separate security review before connecting anything.
3. Store counts locally first. Extend the same SQLite transaction with an outbox of device ID, session ID, sequence, UTC timestamp, cumulative entered/left and reset marker. Retry in order with backoff and acknowledge durable writes. Deduplicate on device/session/sequence and reconcile missing ranges before reporting complete history. Preserve event time and server receipt time. Never sum cumulative snapshots. Keep test sessions separate.
4. The remote selector groups computers by location. Display the selected device, active session, latest confirmed totals, last contact and sync age. Send a heartbeat every 10 seconds. Mark a device offline after 30 seconds without one. Show capture running, stopped, stalled or failed separately. Keep stale values visibly dated.
5. Operators may request only start of a preconfigured profile or stop of a specific session. Check current device/session revision and access on every request. Reject offline operations. Give commands unique IDs and short expiry, deduplicate after retries, and show pending until the device acknowledges actual state. Never replay a stale start after reconnect. Local stop takes precedence.
6. Retain only approved count metadata. Define deletion windows, encryption at rest, backup/restore, access logs, device loss recovery and alerting before rollout. Test tenant isolation, duplicate delivery, replay, clock skew, disconnects and revoked identities.
7. Remote preview is absent. Any future preview needs a separate decision, local consent, per-session authorization, visible indicator, explicit expiration and an encrypted transport. Default to off. No snapshots or recording.

Security references include the [OWASP REST guidance](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html) and [CSRF prevention guidance](https://cheatsheetseries.owasp.org/cheatsheets/Cross-Site_Request_Forgery_Prevention_Cheat_Sheet.html).
