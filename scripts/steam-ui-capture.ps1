param(
  [string]$OutDir = "docs/steam-ui-ref"
)
$ErrorActionPreference = "Continue"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
Remove-Item (Join-Path $OutDir "windows-v2.log") -ErrorAction SilentlyContinue
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

# Try to put the virtual desktop at 1600x900 so screenshots have a desktop-like width.
try {
  Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Display {
  [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Ansi)]
  public struct DEVMODE {
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
    public short dmSpecVersion; public short dmDriverVersion; public short dmSize; public short dmDriverExtra;
    public int dmFields; public int dmPositionX; public int dmPositionY; public int dmDisplayOrientation; public int dmDisplayFixedOutput;
    public short dmColor; public short dmDuplex; public short dmYResolution; public short dmTTOption; public short dmCollate;
    [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
    public short dmLogPixels; public int dmBitsPerPel; public int dmPelsWidth; public int dmPelsHeight; public int dmDisplayFlags; public int dmDisplayFrequency;
    public int dmICMMethod; public int dmICMIntent; public int dmMediaType; public int dmDitherType; public int dmReserved1; public int dmReserved2; public int dmPanningWidth; public int dmPanningHeight;
  }
  [DllImport("user32.dll", CharSet = CharSet.Ansi)] public static extern int EnumDisplaySettings(string deviceName, int modeNum, ref DEVMODE devMode);
  [DllImport("user32.dll", CharSet = CharSet.Ansi)] public static extern int ChangeDisplaySettings(ref DEVMODE devMode, int flags);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  public static bool Set(int w, int h) {
    DEVMODE dm = new DEVMODE(); dm.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
    if (EnumDisplaySettings(null, -1, ref dm) == 0) return false;
    dm.dmPelsWidth = w; dm.dmPelsHeight = h; dm.dmFields = 0x80000 | 0x100000;
    return ChangeDisplaySettings(ref dm, 0) == 0;
  }
}
"@
  [void][Display]::Set(1600, 900)
  Get-Process WindowsTerminal -ErrorAction SilentlyContinue | ForEach-Object {
    if ($_.MainWindowHandle -ne 0) { [void][Display]::ShowWindow($_.MainWindowHandle, 6) }
  }
} catch { Write-Host "display resize skipped: $_" }

function Shot([string]$name) {
  try {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $path = Join-Path $OutDir $name
    $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
    $g.Dispose(); $bmp.Dispose()
    Write-Host "shot $name ($($b.Width)x$($b.Height))"
  } catch { Write-Host "shot failed ${name}: $_" }
}

function WindowInfo([string]$tag) {
  $lines = @()
  $lines += "=== $tag $(Get-Date -Format o) ==="
  foreach ($p in Get-Process | Where-Object { $_.MainWindowTitle -ne "" } | Sort-Object ProcessName) {
    $lines += ("{0} | pid={1} | title={2}" -f $p.ProcessName, $p.Id, $p.MainWindowTitle)
  }
  foreach ($n in "steam", "steamwebhelper", "steamservice", "steamerrorreporter", "steamwebhelper") {
    $ps = Get-Process -Name $n -ErrorAction SilentlyContinue
    if ($ps) { $lines += ("proc {0}: {1}" -f $n, (($ps | ForEach-Object { $_.Id }) -join ",")) } else { $lines += "proc ${n}: none" }
  }
  $lines | Out-File -FilePath (Join-Path $OutDir "windows-v2.log") -Append -Encoding utf8
}

$urls = @(
  "https://cdn.cloudflare.steamstatic.com/client/installer/SteamSetup.exe",
  "https://steamcdn-a.akamaihd.net/client/installer/SteamSetup.exe"
)
$installer = Join-Path $env:RUNNER_TEMP "SteamSetup.exe"
$got = $false
foreach ($u in $urls) {
  try {
    Write-Host "downloading $u"
    Invoke-WebRequest -Uri $u -OutFile $installer -UseBasicParsing -TimeoutSec 180
    $sz = (Get-Item $installer).Length
    Write-Host "downloaded $sz bytes"
    if ($sz -gt 1500000) { $got = $true; break }
  } catch { Write-Host "download failed: $_" }
}
if (-not $got) { Write-Host "STEAM_SETUP_DOWNLOAD_FAILED"; exit 1 }

Write-Host "installing Steam silently"
Start-Process -FilePath $installer -ArgumentList "/S" -Wait
$steam = "C:\Program Files (x86)\Steam\steam.exe"
if (-not (Test-Path $steam)) {
  $cand = Get-ChildItem -Path "C:\Program Files*\(x86)*\Steam\steam.exe", "C:\Program Files*\Steam\steam.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
  if ($cand) { $steam = $cand.FullName }
}
Write-Host "steam exe: $steam exists=$(Test-Path $steam)"
if (-not (Test-Path $steam)) { Shot "00-install-failed.png"; exit 2 }

Shot "00-desktop-before.png"
WindowInfo "before-launch"
Start-Process -FilePath $steam -ArgumentList "-no-cef-sandbox"

# Fresh installer runs a first-run self update; the login window appears after it.
$webSeen = 0
$lastShot = -60
for ($i = 1; $i -le 44; $i++) {
  Start-Sleep -Seconds 15
  $elapsed = $i * 15
  $web = Get-Process -Name steamwebhelper -ErrorAction SilentlyContinue
  if ($web) { $webSeen++ } else { $webSeen = 0 }
  if (($elapsed - $lastShot) -ge 30) {
    $tag = ("{0:d2}-t{1}s" -f $i, $elapsed)
    WindowInfo $tag
    Shot "$tag.png"
    $lastShot = $elapsed
  }
  if ($webSeen -ge 3) {
    # steamwebhelper is up for ~45s: the CEF UI (login) should be on screen
    for ($k = 1; $k -le 4; $k++) {
      Start-Sleep -Seconds 10
      $tag = ("90-login+{0}s" -f ($k * 10))
      WindowInfo $tag
      Shot "$tag.png"
    }
    break
  }
}

Start-Sleep -Seconds 3
Shot "99-final.png"
WindowInfo "final"
Get-Process -Name steam, steamwebhelper, steamservice -ErrorAction SilentlyContinue | ForEach-Object { try { $_.Kill() } catch {} }
Write-Host "STEAM_CAPTURE_DONE"
