# People Counter 1.0.0 rehearsal

Keep test builds local. The current preview is 0.9.17. Use a disposable account or isolated test data. Keep production history backed up with the app closed. A previous executable cannot undo a database migration.

## Hardware and installation

Record the operating system, app version, CPU, memory, camera models, USB controllers, capture sizes and processing rate. Keep external networking disabled for these rehearsals. Verify each package against a trusted SHA-256 value before opening it. These tests do not create an account or upload results.

| Target | Available checks | Still to verify |
| --- | --- | --- |
| Windows 11 x64 | [Windows offline kit](desktop/WINDOWS-TEST.md) for simulated camera inputs and generated protected records | Actual installer and Electron window, device enumeration, DPAPI, Start menu, scheduled sign-in, updates, retirement, removal |
| Apple silicon Mac | Packaged CPU, three file workers, signed archive integrity and a disposable upgrade on the build Mac | Installed app from a download, Keychain behavior with a test account, USB devices, distribution signing and notarization |
| Ubuntu 22.04 x64 | DEB contents and checksums verified on the build Mac | Install and upgrade, OS libraries, CPU plugin, local dashboard, preview windows, USB devices, package removal |

On a supported Mac with the project, the following checks use the extracted preview.

```sh
./desktop/Check-Unix.command "dist/0.9.17/People Counter.app"
```

On an Ubuntu test system with a trusted installed copy and this project, run the following command from the project root.

```sh
./desktop/Check-Unix.command /opt/people-counter
```

The script checks the bundled files, runs CPU inference and uses three generated videos. It starts no physical camera. Linux uses its package manager for upgrades and has no native employee enrollment. Keep the machine offline separately. Use the commands only on trusted packages.

## Attended three-camera rehearsal

Use authorized devices and participants in a test environment. Do not store footage, faces, raw device identifiers or names in the report.

1. Aim two fixed cameras across the front of the booth and a third along Open C. Check the overlap, closest and farthest edges, and the view behind displays. Verify the saved plan against actual dimensions. Select **Setup guide** and finish the six steps. The coverage estimate is geometric and cannot account for furniture.
2. Start with all staff features off. Make an independent observer responsible for one tap per person or correctly sized group as they cross. Keep the observer blind to predictions. Run separate checks for both ends of the front, Open C, each overlap, groups of three or more, opposing directions, stops, turns, furniture occlusion, edge pacing and empty space. Repeat with different people or paths after tuning. Keep the final trial independent.
3. Export checks and record observer totals, matches, misses and extras for each direction. Check both precision and recall. The guide flags results below 85% and separately below 80%. No fixed sample size or accuracy guarantee is implied. Count a person walking across an overlap once at the actual perimeter. Never add camera totals.
4. If employee comparison has been authorized, run a separate supervised test with consenting participants. Include returning employees and guests who look similar. Count visitors excluded as staff separately from missed employees. Review every visitor exclusion. Stop automatic exclusion if the results are unreliable. Test revocation, end-of-show expiry, account changes and denial of protected storage access.
5. With three feeds active, disconnect the middle camera. Check that unrelated feeds continue. Try a different device of the same model. Confirm an unexpected device cannot inherit the missing profile. Confirm a manually activated staff filter pauses map totals on camera loss. Reconnect, restore the map and check matching explicitly. Repeat under daily startup.
6. Run for a full 8–12 hours. Include sleep and wake, a supervised application restart, a skipped day, an overnight schedule, next-day startup, low storage and loss of a device. Use disposable hardware for a planned power-loss trial. Compare history and exports before and after recovery. Check for gaps, duplicated events, active schedules, stale approvals and staff state after expiry.
7. Exercise upgrades and rollback on test copies. Check modified and unregistered installations stay intact. Windows needs three managed versions to test retirement. Recheck database compatibility, shortcut targets and the version shown in the app.

## Result sheet

| Build / OS | Edge and scenario | Direction | Observer | App | Matched | Missed | Extra | Guest excluded | Staff missed | Notes |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| | | In | | | | | | | | |
| | | Out | | | | | | | | |

Record any downtime and exclusions with times. Recall is matched divided by observer crossings. Precision is matched divided by app counts. Report a missing denominator as unavailable. Do not substitute a similar net total for event-level matches.

## Release hold

Complete the target-machine checks, independent observer review and protected storage review. Confirm redistribution notices, distribution signatures, notarization and update integrity. Keep the public feed unchanged until the 1.0.0 release. Remote stations remain disabled. GameReady stills are off by default.
