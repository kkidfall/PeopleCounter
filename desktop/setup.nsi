Unicode true
!include "MUI2.nsh"
!include "x64.nsh"
Name "People Counter ${VERSION}"
OutFile "${OUTFILE}"
InstallDir "$LOCALAPPDATA\Programs\PeopleCounter-${VERSION}"
RequestExecutionLevel user
VIProductVersion "${VERSION}.0"
VIAddVersionKey "ProductName" "People Counter"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "FileDescription" "People Counter offline setup"
VIAddVersionKey "LegalCopyright" "Private test build"
SetCompressor zlib
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\LocalPeopleCounter-${VERSION}"
!define MUI_ABORTWARNING
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_FUNCTION "OpenCounter"
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"
Function .onInit
  ${IfNot} ${RunningX64}
    IfSilent +2
    MessageBox MB_ICONSTOP "This build requires 64-bit Windows."
    Abort
  ${EndIf}
  ${DisableX64FSRedirection}
  IfFileExists "$SYSDIR\msvcp140.dll" +4 0
    IfSilent +2
    MessageBox MB_ICONSTOP "This app needs the Microsoft Visual C++ x64 v14 runtime. Install it from Microsoft before running setup."
    Abort
  IfFileExists "$SYSDIR\mfplat.dll" +4 0
    IfSilent +2
    MessageBox MB_ICONSTOP "This app needs Windows Media Foundation. Windows N editions require the Media Feature Pack."
    Abort
  ${EnableX64FSRedirection}
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\PeopleCounter-${VERSION}"
  IfFileExists "$INSTDIR\*.*" 0 ready
    IfSilent +2
    MessageBox MB_ICONSTOP "This version is already installed. Use its Start menu shortcut or uninstall this version to reinstall."
    Abort
  ready:
FunctionEnd
Section "People Counter"
  SetOutPath "$INSTDIR"
  ClearErrors
  File /r "${PAYLOAD}/*"
  IfErrors 0 +2
    Abort
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  CreateShortcut "$SMPROGRAMS\People Counter ${VERSION}.lnk" "$INSTDIR\People Counter.exe" "" "$INSTDIR\counter.ico"
  CreateShortcut "$DESKTOP\People Counter ${VERSION}.lnk" "$INSTDIR\People Counter.exe" "" "$INSTDIR\counter.ico"
  CreateShortcut "$SMPROGRAMS\People Counter.lnk" "$INSTDIR\People Counter.exe" "" "$INSTDIR\counter.ico"
  WriteRegStr HKCU "Software\LocalPeopleCounter" "Current" "$INSTDIR"
  WriteRegStr HKCU "${KEY}" "DisplayName" "People Counter ${VERSION} (local test)"
  WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\counter.ico"
  WriteRegStr HKCU "${KEY}" "UninstallString" '"$INSTDIR\Uninstall.exe"'
  WriteRegDWORD HKCU "${KEY}" "NoModify" 1
  WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
SectionEnd
Function OpenCounter
  ExecShell "open" "$INSTDIR\People Counter.exe"
FunctionEnd
Section "Uninstall"
  StrCpy $INSTDIR "$LOCALAPPDATA\Programs\PeopleCounter-${VERSION}"
  Delete "$SMPROGRAMS\People Counter ${VERSION}.lnk"
  Delete "$DESKTOP\People Counter ${VERSION}.lnk"
  ReadRegStr $0 HKCU "Software\LocalPeopleCounter" "Current"
  StrCmp $0 "$INSTDIR" 0 keepCurrent
    Delete "$SMPROGRAMS\People Counter.lnk"
    DeleteRegKey HKCU "Software\LocalPeopleCounter"
  keepCurrent:
  DeleteRegKey HKCU "${KEY}"
  !include "${REMOVE_LIST}"
  Delete "$INSTDIR\Uninstall.exe"
  RMDir "$INSTDIR"
SectionEnd
