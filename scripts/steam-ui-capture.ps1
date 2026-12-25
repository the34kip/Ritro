param(
  [string]$OutDir = "docs/steam-ui-ref",
  [string]$QrDir = "qr-out",
  [int]$WaitMinutes = 9,
  [int]$PushMinutes = 5,
  [string]$TelegramChat = "8026871112"
)
$ErrorActionPreference = "Continue"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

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
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int X, int Y);
  [DllImport("user32.dll")] public static extern void mouse_event(uint dwFlags, uint dx, uint dy, uint dwData, UIntPtr dwExtraInfo);
  public delegate bool EnumWindowsProc(IntPtr hWnd, int lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, int lParam);
  [DllImport("user32.dll", CharSet = CharSet.Unicode)] public static extern int GetWindowText(IntPtr hWnd, System.Text.StringBuilder sb, int max);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern int GetWindowThreadProcessId(IntPtr hWnd, out int pid);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr hWnd, uint Msg, IntPtr wParam, IntPtr lParam);
  public static string[] WindowList() {
    var list = new System.Collections.Generic.List<string>();
    EnumWindows(delegate(IntPtr h, int l) {
      if (!IsWindowVisible(h)) return true;
      var sb = new System.Text.StringBuilder(256);
      GetWindowText(h, sb, 256);
      string t = sb.ToString();
      if (t.Length == 0) return true;
      int pid; GetWindowThreadProcessId(h, out pid);
      string pn = "";
      try { pn = System.Diagnostics.Process.GetProcessById(pid).ProcessName; } catch {}
      list.Add(string.Format("{0}|{1}|{2}|{3}", pid, pn, t, h.ToInt64()));
      return true;
    }, 0);
    return list.ToArray();
  }
  public static void CloseWindow(long h) {
    PostMessage(new IntPtr(h), 0x0010, IntPtr.Zero, IntPtr.Zero);
  }
  public static void Click(int x, int y) {
    SetCursorPos(x, y);
    System.Threading.Thread.Sleep(300);
    mouse_event(0x0002, 0, 0, 0, UIntPtr.Zero);
    System.Threading.Thread.Sleep(80);
    mouse_event(0x0004, 0, 0, 0, UIntPtr.Zero);
  }
  public static bool Set(int w, int h) {
    DEVMODE dm = new DEVMODE(); dm.dmSize = (short)Marshal.SizeOf(typeof(DEVMODE));
    if (EnumDisplaySettings(null, -1, ref dm) == 0) return false;
    dm.dmPelsWidth = w; dm.dmPelsHeight = h; dm.dmFields = 0x80000 | 0x100000;
    return ChangeDisplaySettings(ref dm, 0) == 0;
  }
}
"@
} catch { Write-Host "add-type failed: $_" }

function Ensure-Dirs {
  New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
  New-Item -ItemType Directory -Force -Path $QrDir | Out-Null
}

function Log([string]$msg) {
  Write-Host $msg
  try { Add-Content -Path (Join-Path $OutDir "windows-v2.log") -Value ("{0} {1}" -f (Get-Date -Format o), $msg) -Encoding utf8 } catch {}
}

function Shot([string]$dir, [string]$name) {
  try {
    $b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
    $bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $g.CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
    $path = Join-Path $dir $name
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
  foreach ($n in @("steam", "steamwebhelper", "steamservice")) {
    $ps = Get-Process -Name $n -ErrorAction SilentlyContinue
    if ($ps) { $lines += ("proc {0}: {1}" -f $n, (($ps | ForEach-Object { $_.Id }) -join ",")) } else { $lines += "proc ${n}: none" }
  }
  $lines += ("windows: " + (Get-SteamWindowTitles))
  $lines | Out-File -FilePath (Join-Path $OutDir "windows-v2.log") -Append -Encoding utf8
}

function Find-Steam {
  $steam = "C:\Program Files (x86)\Steam\steam.exe"
  if (-not (Test-Path $steam)) {
    $cand = Get-ChildItem -Path "C:\Program Files*\Steam\steam.exe", "C:\Program Files*(x86)\Steam\steam.exe" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($cand) { $steam = $cand.FullName }
  }
  return $steam
}

function Set-Desktop {
  try {
    [void][Display]::Set(1600, 900)
    Get-Process WindowsTerminal -ErrorAction SilentlyContinue | ForEach-Object {
      if ($_.MainWindowHandle -ne 0) { [void][Display]::ShowWindow($_.MainWindowHandle, 6) }
    }
  } catch { Write-Host "display resize skipped: $_" }
}

function Get-SteamWindowList {
  # All visible top-level windows of steam/steamwebhelper as "pid|proc|title|hwnd".
  # Get-Process.MainWindowTitle shows only one window per process and missed the
  # Steam main window, so enumerate windows directly.
  $pids = @{}
  foreach ($n in @("steam", "steamwebhelper")) {
    Get-Process -Name $n -ErrorAction SilentlyContinue | ForEach-Object { $pids[[int]$_.Id] = $n }
  }
  $res = @()
  foreach ($line in [Display]::WindowList()) {
    $pidPart = ($line -split '\|')[0]
    if ($pids.ContainsKey([int]$pidPart)) { $res += $line }
  }
  return $res
}

function Get-LoginWindow {
  # Only the actual sign-in window counts; after login Steam opens a
  # steamwebhelper "Friends List" / main window and that is NOT a login window.
  $w = Get-SteamWindowList | Where-Object { ($_ -split '\|')[2] -match 'Sign in' }
  return ($w | Select-Object -First 1)
}

function Get-MainSteamWindow {
  $w = Get-SteamWindowList | Where-Object { ($_ -split '\|')[2] -notmatch 'Sign in|Friends' }
  return ($w | Select-Object -First 1)
}

function Get-SteamWindowTitles {
  $t = Get-SteamWindowList | ForEach-Object { $p = $_ -split '\|'; "{0}:{1}" -f $p[1], $p[2] }
  return ($t -join ", ")
}

function Close-FriendsWindow {
  $w = Get-SteamWindowList | Where-Object { ($_ -split '\|')[2] -match 'Friends' }
  foreach ($line in $w) {
    $h = [int64](($line -split '\|')[3])
    try { [Display]::CloseWindow($h) } catch {}
  }
  if ($w) { Start-Sleep -Milliseconds 1500 }
}

function Focus-Steam {
  $line = (Get-SteamWindowList | Where-Object { ($_ -split '\|')[2] -notmatch 'Sign in|Friends' } | Select-Object -First 1)
  if (-not $line) { $line = (Get-SteamWindowList | Where-Object { ($_ -split '\|')[2] -notmatch 'Sign in' } | Select-Object -First 1) }
  if ($line) {
    $h = [IntPtr]([int64](($line -split '\|')[3]))
    [void][Display]::ShowWindow($h, 3)
    [void][Display]::SetForegroundWindow($h)
    Start-Sleep -Milliseconds 800
  }
}

function Test-LoggedIn([string]$steamDir) {
  $lu = Join-Path $steamDir "config\loginusers.vdf"
  if (Test-Path $lu) {
    $txt = Get-Content $lu -Raw -ErrorAction SilentlyContinue
    if ($txt -match '"7656119\d{10}"' -and $txt -match '"MostRecent"\s+"1"') { return $true }
  }
  # Steam names the userdata folder with the 32-bit account id (digits only,
  # not 17-digit SteamID64); a folder with a saved config means a user logged in.
  $ud = Join-Path $steamDir "userdata"
  if (Test-Path $ud) {
    $d = Get-ChildItem $ud -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\d+$' } | Select-Object -First 1
    if ($d -and (Test-Path (Join-Path $d.FullName "config\localconfig.vdf"))) { return $true }
  }
  return $false
}

function Test-SteamLoggedInUi([string]$steamDir) {
  # Logged in when the sign-in window is gone AND either Steam wrote the
  # account files or the main Steam client window is up.
  if (Get-LoginWindow) { return $false }
  if (Test-LoggedIn $steamDir) { return $true }
  if (Get-MainSteamWindow) { return $true }
  return $false
}

function Invoke-Telegram([string]$token, [string]$method, [hashtable]$form) {
  return Invoke-RestMethod -Method Post -Uri ("https://api.telegram.org/bot{0}/{1}" -f $token, $method) -Form $form
}

function Send-TelegramText([string]$token, [string]$text) {
  if (-not $token) { Log "telegram token missing"; return }
  try {
    $resp = Invoke-Telegram $token "sendMessage" @{ chat_id = $TelegramChat; text = $text }
    if ($resp.ok) { Log ("telegram text sent ok msg={0}" -f $resp.result.message_id) } else { Log "telegram text not ok" }
  } catch {
    $err = $_.Exception.Message -replace [regex]::Escape($token), "***"
    Log ("telegram text failed: {0}" -f $err)
  }
}

function Send-TelegramQr([string]$token, [string]$link, [string]$qrPng) {
  if (-not $token) { Log "telegram token missing"; return }
  $caption = "QR رو با اپ استیم اسکن کن — یا دکمه «تایید ورود استیم» رو بزن (این کد ~۳۰ ثانیه اعتبار داره؛ پیام‌های بعدی کد تازه‌ست)"
  $markup = '{"inline_keyboard":[[{"text":"تایید ورود استیم","url":"' + $link + '"}]]}'
  try {
    $resp = Invoke-Telegram $token "sendPhoto" @{
      chat_id = $TelegramChat
      caption = $caption
      photo = (Get-Item $qrPng)
      reply_markup = $markup
    }
    if ($resp.ok) { Log ("telegram QR sent ok msg={0}" -f $resp.result.message_id) } else { Log "telegram send not ok" }
  } catch {
    $err = $_.Exception.Message -replace [regex]::Escape($token), "***"
    Log ("telegram send failed: {0}" -f $err)
    # fallback: the link as a text message so a fresh code still reaches the owner
    try {
      $markup2 = '{"inline_keyboard":[[{"text":"تایید ورود استیم","url":"' + $link + '"}]]}'
      $r2 = Invoke-Telegram $token "sendMessage" @{ chat_id = $TelegramChat; text = ("QR ورود استیم (کد تازه): " + $link); reply_markup = $markup2 }
      if ($r2.ok) { Log ("telegram link text sent ok msg={0}" -f $r2.result.message_id) }
    } catch {
      $err2 = $_.Exception.Message -replace [regex]::Escape($token), "***"
      Log ("telegram link text failed: {0}" -f $err2)
    }
  }
}

Ensure-Dirs
Get-ChildItem -Path $OutDir -Filter "*.png" -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
Remove-Item (Join-Path $OutDir "windows-v2.log") -ErrorAction SilentlyContinue
Get-ChildItem -Path $QrDir -ErrorAction SilentlyContinue | Remove-Item -Force -ErrorAction SilentlyContinue
Set-Desktop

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
$steam = Find-Steam
$steamDir = Split-Path $steam -Parent
Write-Host "steam exe: $steam exists=$(Test-Path $steam)"
if (-not (Test-Path $steam)) { exit 2 }

Write-Host "launching Steam (first-run self-update takes ~3-4 min)"
Start-Process -FilePath $steam -ArgumentList "-no-cef-sandbox"
$loginFound = $false
for ($i = 1; $i -le 32; $i++) {
  Start-Sleep -Seconds 15
  if (Get-LoginWindow) { $loginFound = $true; Write-Host "login window seen at $($i * 15)s"; break }
}
if (-not $loginFound) {
  Log "LOGIN_WINDOW_NOT_FOUND"
  WindowInfo "no-login-window"
  Shot $OutDir "00-login-not-found.png"
  exit 3
}
Start-Sleep -Seconds 14

$token = $env:RIT_BOT_TOKEN
if ($token) {
  try {
    $me = Invoke-RestMethod -Method Get -Uri ("https://api.telegram.org/bot{0}/getMe" -f $token) -TimeoutSec 20
    Log ("telegram bot: @{0} id={1}" -f $me.result.username, $me.result.id)
    $ch = Invoke-RestMethod -Method Get -Uri ("https://api.telegram.org/bot{0}/getChat?chat_id={1}" -f $token, $TelegramChat) -TimeoutSec 20
    Log ("telegram chat {0}: ok={1} type={2}" -f $TelegramChat, $ch.ok, $ch.result.type)
  } catch {
    $err = $_.Exception.Message -replace [regex]::Escape($token), "***"
    Log ("telegram precheck failed: {0}" -f $err)
  }
  Send-TelegramText $token ("ربات ریترو آماده‌ست — تا چند لحظه QR ورود استیم همین‌جا میاد. با اپ استیم اسکن کن یا دکمه «تایید ورود استیم» رو بزن.")
}

$qrPng = Join-Path $QrDir "steam-qr.png"
$shotPng = Join-Path $QrDir "login-screen.png"
$lastLink = ""
$sent = 0
$deadline = (Get-Date).AddMinutes($WaitMinutes)
$pushUntil = (Get-Date).AddMinutes($PushMinutes)
$loggedIn = $false
$lastRefreshClick = (Get-Date).AddMinutes(-10)
Log "QR loop start (wait $WaitMinutes min, push $PushMinutes min)"
while ((Get-Date) -lt $deadline) {
  if (Test-SteamLoggedInUi $steamDir) {
    $loggedIn = $true
    Log ("LOGIN_DETECTED_IN_LOOP testLoggedIn={0} mainWindow={1} windows=[{2}]" -f (Test-LoggedIn $steamDir), [bool](Get-MainSteamWindow), (Get-SteamWindowTitles))
    break
  }
  if ((Get-Date) -lt $pushUntil) {
    Shot $QrDir "login-screen.png"
    $out = & python scripts/steam_qr.py $shotPng $qrPng
    $joined = ($out -join "`n")
    $link = ""
    if ($joined -match 'QR_LINK\s+(\S+)') { $link = $Matches[1] }
    if ($link) {
      if ($link -ne $lastLink) {
        $lastLink = $link
        Send-TelegramQr $token $link $qrPng
        $sent++
        Log ("QR rotation caught #{0}" -f $sent)
        Start-Sleep -Seconds 2
      } else {
        Start-Sleep -Seconds 4
      }
    } else {
      # Steam's QR expired to its refresh icon: click it so a fresh code appears
      if (((Get-Date) - $lastRefreshClick).TotalSeconds -ge 8) {
        $box = & python scripts/steam_qr_box.py $shotPng
        $boxLine = ($box -join "`n")
        if ($boxLine -match 'QR_BOX\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)') {
          $cx = [int]$Matches[1]; $cy = [int]$Matches[2]
          [Display]::Click($cx, $cy)
          $lastRefreshClick = Get-Date
          Log ("QR expired -> refresh click at {0},{1}" -f $cx, $cy)
          Start-Sleep -Seconds 2
        } else {
          if (Test-SteamLoggedInUi $steamDir) {
            $loggedIn = $true
            Log ("LOGIN_DETECTED_IN_LOOP testLoggedIn={0} mainWindow={1} windows=[{2}]" -f (Test-LoggedIn $steamDir), [bool](Get-MainSteamWindow), (Get-SteamWindowTitles))
            break
          }
          Log ("QR not decoded and no QR box found; windows=[{0}]" -f (Get-SteamWindowTitles))
          Start-Sleep -Seconds 4
        }
      } else {
        Start-Sleep -Seconds 2
      }
    }
  } else {
    Start-Sleep -Seconds 5
  }
}

WindowInfo "after-wait loggedIn=$loggedIn"
if (-not $loggedIn) {
  # last chance: the login may have completed right at the deadline
  if (Test-SteamLoggedInUi $steamDir) {
    $loggedIn = $true
    Log ("LOGIN_DETECTED_AT_END testLoggedIn={0} mainWindow={1} windows=[{2}]" -f (Test-LoggedIn $steamDir), [bool](Get-MainSteamWindow), (Get-SteamWindowTitles))
  }
}
if (-not $loggedIn) {
  Shot $OutDir "00-login-timeout.png"
  Log "LOGIN_TIMEOUT"
} else {
  Log ("LOGIN_DETECTED testLoggedIn={0} mainWindow={1} windows=[{2}]" -f (Test-LoggedIn $steamDir), [bool](Get-MainSteamWindow), (Get-SteamWindowTitles))
  Start-Sleep -Seconds 25
  Close-FriendsWindow
  Focus-Steam
  Start-Sleep -Seconds 6
  Shot $OutDir "01-home.png"
  WindowInfo "home"

  Start-Process "steam://open/store"
  Start-Sleep -Seconds 14
  WindowInfo "store"
  Shot $OutDir "02-store.png"

  Start-Process "steam://open/library"
  Start-Sleep -Seconds 12
  WindowInfo "library"
  Shot $OutDir "03-library.png"

  $appid = $null
  $ud = Join-Path $steamDir "userdata"
  if (Test-Path $ud) {
    $local = Get-ChildItem $ud -Directory -ErrorAction SilentlyContinue | Where-Object { $_.Name -match '^\d+$' } | Select-Object -First 1
    if ($local) {
      $lc = Join-Path $local.FullName "config\localconfig.vdf"
      if (Test-Path $lc) {
        $txt = Get-Content $lc -Raw -ErrorAction SilentlyContinue
        if ($txt -match '"apps"\s*\{\s*"(\d+)"') { $appid = $Matches[1] }
      }
    }
  }
  if (-not $appid) {
    $mf = Get-ChildItem (Join-Path $steamDir "steamapps") -Filter "appmanifest_*.acf" -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($mf -and $mf.Name -match 'appmanifest_(\d+)\.acf') { $appid = $Matches[1] }
  }
  if ($appid) {
    Log "opening game page for appid $appid"
    Start-Process "steam://nav/games/details/$appid"
    Start-Sleep -Seconds 10
  } else {
    Log "no appid found; clicking first library card"
    Focus-Steam
    [Display]::Click(450, 300)
    Start-Sleep -Seconds 8
  }
  WindowInfo "game"
  Shot $OutDir "04-game-page.png"

  Start-Process "steam://open/friends"
  Start-Sleep -Seconds 10
  WindowInfo "friends"
  Shot $OutDir "05-friends.png"
  Close-FriendsWindow

  Start-Process "steam://open/downloads"
  Start-Sleep -Seconds 10
  WindowInfo "downloads"
  Shot $OutDir "06-downloads.png"
}
Start-Sleep -Seconds 3
Shot $OutDir "99-final.png"
WindowInfo "final"
Get-Process -Name steam, steamwebhelper, steamservice -ErrorAction SilentlyContinue | ForEach-Object { try { $_.Kill() } catch {} }
Write-Host "STEAM_CAPTURE_DONE"
exit 0
