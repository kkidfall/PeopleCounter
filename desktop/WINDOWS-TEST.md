# People Counter Windows test

Use this private test kit on your own Windows 11 x64 PC. Extract the complete ZIP to a short local folder such as C:\PCtest. Keep the files together. The kit uses the files staged for the 0.6.2 installer and requires no installation. It is unsigned. Verify the ZIP against the trusted SHA-256 before use. Keep system protections enabled. No administrator access is required.

## First check without cameras

Double-click **Check-Windows.cmd**. Alternatively, from PowerShell in the extracted folder run the following command to avoid the pause at the end.

```powershell
& ".\Counter\engine\python.exe" -I -S -B -X utf8 ".\windows_check.py"
```

This checks file hashes and runs a blank-image CPU test with telemetry declined. It uses a temporary data directory, requests device metadata and reports counts only. It checks 12 labeled synthetic frames over private pipes, then exits. It does not test the Electron window, activate cameras or write a diagnostic report. The inventory counts overlap. Do not add them together. A result of fewer than three selectable sources is worth investigating even if the command exits successfully.

## What to give the Windows chat

Open this extracted folder as a local project in the Windows desktop app. Use the native Windows agent. Start a new chat with this request.

> Read WINDOWS-TEST.md. Check the local People Counter 0.6.2 test kit with the camera-free command above. The Windows 0.6.1 title appeared over an older dashboard that said “The first two use device indices 0 and 1” and showed two separate OpenCV windows. I expect two USB cameras plus one integrated webcam. Report the version, test outcome and source counts separately. Check for an older People Counter listening on local port 8766 without contacting it, stopping anything or reading personal data. If I approve running the UI, verify the version badge and a single embedded synthetic demo in the same window. Do not install anything, change system security, enable remote access, use physical cameras, or send camera data. Ask before any test that would open cameras.

## Optional visual check by the owner

Stop older feeds, choose **Quit app** and close old People Counter windows first. The normal app uses the existing Windows history directory. Back it up before testing if needed. Run **Counter → People Counter.exe**. The in-app badge should say **0.6.2 · Windows**, with **Connected cameras** and **Camera diagnostics**. The saved profiles can show only two defaults until another camera is used. Choose **Single camera & demo** and **Start demo** to check the embedded preview without capturing real video. Close via **Quit app**.

If you want to test physical feeds yourself, disconnect any remote viewer and close screen sharing first. Under **Camera monitor** select the three devices, then **Start selected**. Verify three live tiles at the top, correct device names, spot labels and individual stops. No extra OpenCV windows should appear. Use **Stop all** before returning to a connected session. Never submit webcam images, device paths, serial numbers or login codes.

If Windows blocks the app, keep those protections in place. The prerequisites are a Windows x64 desktop with the Visual C++ runtime and Windows media components. Do not install missing prerequisites without approval.
