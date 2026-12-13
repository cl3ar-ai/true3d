# True 3D  -  Copyright (c) 2026 cl3ar-ai (@not_contained)  -  MIT licence  -  https://github.com/cl3ar-ai/true3d
# front_window.ps1 -Id <process id> : brings that process's main window to the front (no keystrokes) and says which window is in front. Exit 0 = it is in front.
param([int]$Id)
Add-Type @'
using System; using System.Runtime.InteropServices;
public class FW {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr a, int x, int y, int cx, int cy, uint f);
}
'@
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'game_check.ps1'); if ($LASTEXITCODE -ne 0) { exit 3 }
$h = (Get-Process -Id $Id).MainWindowHandle
[void][FW]::ShowWindow($h, 9); [void][FW]::SetWindowPos($h, [IntPtr](-1), 0, 0, 0, 0, 0x43); [void][FW]::SetWindowPos($h, [IntPtr](-2), 0, 0, 0, 0, 0x43); [void][FW]::SetForegroundWindow($h)
Start-Sleep -Milliseconds 400; $now = [FW]::GetForegroundWindow(); "window: $h   foreground: $now"
if ($now -eq $h) { exit 0 } else { exit 2 }
