# Source and license review

Both repositories are local shallow Git checkouts in `references/`, inspected as text. OpenDataCam is a partial checkout of source, configuration, build files, manifests, README and license, omitting media and unrelated paths. Real-time-object-detection has its source tree checked out. No upstream code was run. Neither project, its assets, its pretrained weights nor its dependency tree is imported or copied into the new implementation.

## OpenDataCam

[Snapshot 7080baa](https://github.com/opendatacam/opendatacam/tree/7080baa3e212c85fb1283a22a49d82019edeeb87) · [local MIT license](references/opendatacam/LICENSE)

Reviewed server/Opendatacam.js, tracker helpers, counting-area components, config.json, package manifests and Docker recipes. Darknet supplies detections. A JavaScript tracker associates them over time. The server evaluates directional line intersections and polygon membership and can record results. The useful idea here is a separately editable zone with entry and exit events.

React, Next.js and Express are MIT. The [moving-things tracker](https://github.com/opendatacam/node-moving-things-tracker) advertises MIT, with 0.9.1 selected by the lockfile. The MongoDB Node driver is Apache-2.0. MongoDB server licensing depends on version and is separate from the driver. The [Darknet license](https://github.com/AlexeyAB/darknet/blob/master/LICENSE) includes a public-domain statement. The build references externally obtained yolov4.weights and yolov4-tiny.weights. A separate clear grant for those particular weight files was not established from the inspected material. The project's MIT grant alone cannot establish permission for the weights. Neither is needed here.

## Real-time-object-detection

[Snapshot ad96795](https://github.com/Medamineelkhattabi/Real-time-object-detection/tree/ad9679547ef1155408d86cc679c4c10ce0eef797) · [local MIT license](references/Real-time-object-detection/LICENSE) · [dependency notice](references/Real-time-object-detection/NOTICE.md)

Reviewed backend requirements, settings, detector, tracker, line counter, frontend manifest and notices. The backend uses YOLO, velocity prediction, overlap matching and track expiry. Its line counter remembers counted IDs to suppress further crossings. Here a track can cross repeatedly. Matching uses distances between predicted foot positions.

FastAPI, React and SQLAlchemy are MIT. Uvicorn and NumPy use BSD terms. OpenCV core is Apache-2.0. The notice groups Starlette with MIT packages, but [Starlette](https://github.com/encode/starlette/blob/master/LICENSE.md) uses BSD terms. The pinned ultralytics 8.3.55 and default yolov8n.pt weights are subject to [Ultralytics licensing](https://www.ultralytics.com/license) (AGPL-3.0 or applicable commercial terms). The project notice identifies COCO annotations as CC BY 4.0. Dataset annotations, images and trained weights have distinct terms. No Ultralytics software, dataset or model is used here.

## New desktop app

- Python uses the PSF license. [NumPy](https://pypi.org/project/numpy/1.26.4/) uses BSD-3-Clause with additional notices for bundled libraries.
- [OpenCV Python wheels](https://github.com/opencv/opencv-python#licensing) use MIT packaging scripts, Apache-2.0 OpenCV, LGPL-2.1 FFmpeg and, for Linux desktop wheels, LGPL-3.0 Qt 5. Check the wheel's third-party notices for the exact build.
- [OpenVINO](https://github.com/openvinotoolkit/openvino/blob/2025.1.0/LICENSE) and [openvino-telemetry](https://pypi.org/project/openvino-telemetry/2025.1.0/) use Apache-2.0. [Packaging](https://pypi.org/project/packaging/24.2/) offers Apache-2.0 or BSD terms.
- Intel's [person-detection-retail-0013 manifest](https://github.com/openvinotoolkit/open_model_zoo/blob/master/models/intel/person-detection-retail-0013/model.yml) explicitly points to the [Apache-2.0 model license](https://github.com/openvinotoolkit/open_model_zoo/blob/master/LICENSE). Only the FP16 XML and BIN are intended. Their published checksums are recorded in detector.py.

This review covers the design choices and principal dependencies. It is not a complete audit of every historical transitive package or binary. Preserve upstream notices with the reference copies. Before any future distribution, review the actual binaries, models and their notice and source obligations. No distribution license has been chosen for the original app code.

## Offline head benchmark only

The [TinyLens head-detector-small model card](https://huggingface.co/tinylens/head-detector-small/blob/c9ec90d7414daf7e2453577437ccd18dd392ae4d/README.md) explicitly identifies Apache-2.0 for the weights and code. Its stated starting point is the Apache-2.0 D-FINE nano COCO checkpoint from ustc-community. The publisher reports training on Open Images V7 annotations under CC BY 4.0 and Flickr images under CC BY 2.0. No training images, source code, package or inference service from that publisher was used. The [Apache 2.0 license](https://www.apache.org/licenses/LICENSE-2.0) includes notice and attribution obligations if distributing copies. Preserve applicable notices and verify the release contents before distributing. The ONNX file remains in the ignored .local folder and outside the desktop build.

The publisher's Hugging Face model metadata and license text were checked before downloading [onnx/model.onnx](https://huggingface.co/tinylens/head-detector-small/resolve/c9ec90d7414daf7e2453577437ccd18dd392ae4d/onnx/model.onnx), 17,973,091 bytes. The published LFS SHA-256 matched the local file and is enforced in head_detector.py.

The alternative [YOLO26n CrowdHuman head model](https://huggingface.co/wesjos/YOLO26n-Crowdhuman-Head-Detection) explicitly restricts commercial use. [SCUT-HEAD](https://github.com/HCIILAB/SCUT-HEAD-Dataset-Release) limits dataset use to academic research. I excluded these candidates from this trade show evaluation.

## Tracking algorithms

The local adaptations in tracking.py follow the published concepts in [ByteTrack, Zhang et al.](https://arxiv.org/abs/2110.06864) and [OC-SORT, Cao et al.](https://arxiv.org/abs/2203.14360). The upstream [ByteTrack](https://github.com/FoundationVision/ByteTrack) and [OC-SORT](https://github.com/noahcao/OC_SORT) implementations use MIT licenses. Their source, weights and packages are not bundled or run. Local assignment, filtering and geometry code uses the standard library. See [the comparison](benchmark/OPTIONS.md) for alternative project notes and [paired footage attribution](benchmark/PAIRS.md) for additional licensed inputs.

## Windows desktop shell and connected cameras in 0.6.0

The private Windows package embeds the [Electron v45.8.2 release](https://github.com/electron/electron/releases/tag/v45.8.2), file `electron-v45.8.2-win32-x64.zip`. The [official digest list](https://github.com/electron/electron/releases/download/v45.8.2/SHASUMS256.txt) and the build pin both specify SHA-256 `995589212d0daceb6e37e828dcc565765c343aba9bf2b7acbc4f912c8b1be3b3`. The runtime contains Chromium and Node.js. The payload preserves the [MIT license](https://github.com/electron/electron/blob/v45.8.2/LICENSE) in LICENSE and upstream Chromium component notices in LICENSES.chromium.html. Check all bundled third-party terms and required corresponding source provisions before any distribution. The launcher, isolated preload, device mapping and offline update flow are project code. We added no npm modules, web fonts or externally hosted assets. The window uses the system font. See [Electron distribution](https://www.electronjs.org/docs/latest/tutorial/application-distribution) and [security recommendations](https://www.electronjs.org/docs/latest/tutorial/security).

Camera discovery reads operating system metadata. Windows uses the [DirectShow system device enumerator](https://learn.microsoft.com/en-us/windows/win32/directshow/using-the-system-device-enumerator) with [OpenCV DirectShow](https://github.com/opencv/opencv/blob/4.11.0/modules/videoio/src/cap_dshow.cpp) for capture. Mac uses AVFoundation with the [OpenCV AVFoundation ordering](https://github.com/opencv/opencv/blob/4.11.0/modules/videoio/src/cap_avfoundation_mac.mm). Linux uses sysfs and V4L2. These interfaces use the user's OS and drivers. No camera driver or vendor SDK is bundled. No detector or Python dependency was changed for this release.

The Mac app uses its existing AppKit and WebKit host, the bundled Python standard library and built-in macOS ditto, codesign and directory swap support. No updater library, external feed or credentials are required. The bundle uses a local ad hoc signature. The update process keeps the macOS quarantine attribute when present.

## Additional Windows metadata checks in 0.6.1

The project also queries [Media Foundation source enumeration](https://learn.microsoft.com/en-us/windows/win32/medfound/enumerating-video-capture-devices) in the same order used by [OpenCV MSMF](https://github.com/opencv/opencv/blob/4.11.0/modules/videoio/src/cap_msmf.cpp). It uses Windows Configuration Manager for [present video camera interfaces](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/kscategory-video-camera) and [bus-reported descriptions](https://learn.microsoft.com/en-us/windows-hardware/drivers/install/devpkey-device-busreporteddevicedesc). These are system APIs. The app reads names, identifiers and driver properties locally. Only names, a hashed device key, driver indices, model details, USB vendor and product codes when available and scan status go to the local interface. No driver scan activates a video source. Both capture APIs use the existing OpenCV wheel. The Windows packages include no additional registry, driver or webcam software.

## Windows desktop isolation in 0.6.2

The Windows shell uses a [session-specific Electron protocol](https://www.electronjs.org/docs/latest/api/protocol) for packaged HTML, CSS and JavaScript. Control messages and previews use the spawned engine's private pipes. This removes dependency on a shared HTTP address. See the [Python 3.11 HTTPServer address reuse setting](https://github.com/python/cpython/blob/v3.11.9/Lib/http/server.py#L120-L124) and [Microsoft's description of port reuse on Windows](https://learn.microsoft.com/en-us/windows/win32/winsock/using-so-reuseaddr-and-so-exclusiveaddruse). No added third-party dependencies or models.

## GitHub updates in 0.6.5

The desktop release client uses Python's standard library, the [GitHub Releases API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release), [release assets](https://docs.github.com/en/rest/releases/assets#get-a-release-asset). The public feed requires no credentials. Legacy custom private configurations use Windows [CredReadW](https://learn.microsoft.com/en-us/windows/win32/api/wincred/nf-wincred-credreadw) or macOS Keychain. No new packages or models were added. The Mac build retains the bundled interpreter's rejected certificate file so it can initialize its own TLS context. See GITHUB-UPDATES.md for the automatic checks, opt-out and trust boundaries.

## Overlap proposals in 0.6.6

The optional markerless alignment uses SIFT features, reciprocal descriptor matching and RANSAC homography estimation in the existing OpenCV package. It needs no additional model or service. Both workers exclude detected person boxes and compare two samples locally. The coordinator discards the temporary feature sets. Saving keeps the approved geometry, camera profile IDs and shared areas. No images or descriptors are included in the saved plan or count exports. A stationary surface can still be a wall or table. Verify the suggested floor patch in both views before use.

## Walking and five-point alignment in 0.6.7

The walk option reuses the packaged Intel detector and existing OpenCV and NumPy libraries. Each worker briefly compares box bottoms and heights. For up to 30 seconds the coordinator holds time-stamped positions in memory to fit and check a floor mapping. No face matching, persistent person identifiers, walking traces or camera images are added to the saved data. The five-point option checks the fifth location independently with the project's existing perspective transform. The saved plan contains only the two profile IDs, preview sizes, approved four-corner geometry, scale and areas. The offline test uses a moving crop of the existing public Oval Office photo. No new software or model is required.

## Booth-wide matching in 0.6.8

Independent landmarks use the existing OpenCV affine and perspective transforms and NumPy. The local booth total reuses this project's assignment algorithm. For a short interval, the coordinator receives crossing direction, time and coordinates over local worker pipes. It saves configuration, calibration and aggregate counts. It does not store these crossing positions or identify people. The three-worker test uses the same public standing-person control. Real paired checks use the previously credited CAVIAR material and local visual annotations. No model, dependency or production pin changed.

## Draw-once boundaries in 0.6.9

The project’s own projection and clipping code reuses the existing local camera matches and counters. This update adds no runtime dependencies, model files or external services. The offline three-view controls reuse the existing public photo fixture in synthetic videos.

## Local 0.9.2 preview

Optional event storage uses the OS APIs already on the target machine. No additional runtime or model is bundled for this feature. Windows calls [CryptProtectData](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) and [CryptUnprotectData](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptunprotectdata) with current-user protection. Mac uses [SecItem](https://developer.apple.com/documentation/security/keychain-items) with the default file-based Keychain. See [Apple TN3137](https://developer.apple.com/documentation/technotes/tn3137-on-mac-keychains) for its access model. OS storage calls require native validation before deployment.

The optional native staff matching feature uses two existing OpenCV 4.11.0.86 cascade files, both distributed unmodified inside the five pinned packages. The frontal face detector is by Rainer Lienhart and the eye detector is by Shameem Hameed. The original notices are reproduced below. The local binary pattern comparison is project code. There is no cloud comparison or new recognition model. Treat all templates as biometric data. See STUDIO.md before enabling.

The crowded crop experiment uses the existing local benchmark assets and annotations. The head model and benchmark clips are excluded from the installers.

### haarcascade_frontalface_default.xml

```text
Stump-based 24x24 discrete(?) adaboost frontal face detector.
    Created by Rainer Lienhart.

////////////////////////////////////////////////////////////////////////////////////////

  IMPORTANT: READ BEFORE DOWNLOADING, COPYING, INSTALLING OR USING.

  By downloading, copying, installing or using the software you agree to this license.
  If you do not agree to this license, do not download, install,
  copy or use the software.


                        Intel License Agreement
                For Open Source Computer Vision Library

 Copyright (C) 2000, Intel Corporation, all rights reserved.
 Third party copyrights are property of their respective owners.

 Redistribution and use in source and binary forms, with or without modification,
 are permitted provided that the following conditions are met:

   * Redistribution's of source code must retain the above copyright notice,
     this list of conditions and the following disclaimer.

   * Redistribution's in binary form must reproduce the above copyright notice,
     this list of conditions and the following disclaimer in the documentation
     and/or other materials provided with the distribution.

   * The name of Intel Corporation may not be used to endorse or promote products
     derived from this software without specific prior written permission.

 This software is provided by the copyright holders and contributors "as is" and
 any express or implied warranties, including, but not limited to, the implied
 warranties of merchantability and fitness for a particular purpose are disclaimed.
 In no event shall the Intel Corporation or contributors be liable for any direct,
 indirect, incidental, special, exemplary, or consequential damages
 (including, but not limited to, procurement of substitute goods or services;
 loss of use, data, or profits; or business interruption) however caused
 and on any theory of liability, whether in contract, strict liability,
 or tort (including negligence or otherwise) arising in any way out of
 the use of this software, even if advised of the possibility of such damage.
```

### haarcascade_eye.xml

```text
Stump-based 20x20 frontal eye detector.
    Created by Shameem Hameed (http://umich.edu/~shameem)

////////////////////////////////////////////////////////////////////////////////////////

  IMPORTANT: READ BEFORE DOWNLOADING, COPYING, INSTALLING OR USING.

  By downloading, copying, installing or using the software you agree to this license.
  If you do not agree to this license, do not download, install,
  copy or use the software.


                        Intel License Agreement
                For Open Source Computer Vision Library

 Copyright (C) 2000, Intel Corporation, all rights reserved.
 Third party copyrights are property of their respective owners.

 Redistribution and use in source and binary forms, with or without modification,
 are permitted provided that the following conditions are met:

   * Redistribution's of source code must retain the above copyright notice,
     this list of conditions and the following disclaimer.

   * Redistribution's in binary form must reproduce the above copyright notice,
     this list of conditions and the following disclaimer in the documentation
     and/or other materials provided with the distribution.

   * The name of Intel Corporation may not be used to endorse or promote products
     derived from this software without specific prior written permission.

 This software is provided by the copyright holders and contributors "as is" and
 any express or implied warranties, including, but not limited to, the implied
 warranties of merchantability and fitness for a particular purpose are disclaimed.
 In no event shall the Intel Corporation or contributors be liable for any direct,
 indirect, incidental, special, exemplary, or consequential damages
 (including, but not limited to, procurement of substitute goods or services;
 loss of use, data, or profits; or business interruption) however caused
 and on any theory of liability, whether in contract, strict liability,
 or tort (including negligence or otherwise) arising in any way out of
 the use of this software, even if advised of the possibility of such damage.
```
