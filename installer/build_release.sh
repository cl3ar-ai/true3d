#!/bin/bash
# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# build_release.sh <version>: packs the committed files into dist/True3D-<version>-windows.zip and, with Windows' own IExpress,
# into dist/True3D-Setup-<version>.exe (a self-extracting file that unpacks the zip to a temp folder and starts Setup.cmd).
set -e; V="$1"; cd "$(dirname "$0")/.."; mkdir -p dist; rm -f "dist/True3D-$V-windows.zip" "dist/True3D-Setup-$V.exe"
git archive --format=zip --prefix="True3D-$V/" -o "dist/True3D-$V-windows.zip" HEAD
B="dist/_sfx"; rm -rf "$B"; mkdir -p "$B"; cp "dist/True3D-$V-windows.zip" "$B/payload.zip"
printf '@echo off\r\ntitle True 3D setup\r\nset "T=%%TEMP%%\True3DSetup-%s"\r\nif exist "%%T%%" rmdir /s /q "%%T%%"\r\npowershell -NoProfile -ExecutionPolicy Bypass -Command "Expand-Archive -LiteralPath '"'"'%%~dp0payload.zip'"'"' -DestinationPath '"'"'%%T%%'"'"' -Force"\r\ncall "%%T%%\True3D-%s\Setup.cmd"\r\n' "$V" "$V" > "$B/boot.cmd"
BS=$(printf "\134"); W=$(cygpath -w "$PWD/$B"); OUT=$(cygpath -w "$PWD/dist/True3D-Setup-$V.exe")
cat > "$B/setup.sed" <<SED
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=0
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=
TargetName=$OUT
FriendlyName=True 3D $V setup
AppLaunched=cmd /c boot.cmd
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[SourceFiles]
SourceFiles0=${W}${BS}
[SourceFiles0]
boot.cmd=
payload.zip=
SED
unix2dos -q "$B/setup.sed" 2>/dev/null || sed -i 's/$/\r/' "$B/setup.sed"
powershell -NoProfile -Command "\$p = Start-Process iexpress -ArgumentList '/N','/Q','$(cygpath -w "$PWD/$B/setup.sed")' -Wait -PassThru; exit \$p.ExitCode"
ls -la dist/ | grep -v _sfx; sha256sum "dist/True3D-$V-windows.zip" "dist/True3D-Setup-$V.exe"
