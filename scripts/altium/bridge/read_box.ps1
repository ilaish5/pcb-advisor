# Prints the text painted in a window, read by Windows' own OCR (a Delphi message box draws its message as a label: no window or
# accessibility API holds it). Looks only. Usage: read_box.ps1 -Handle <hwnd>   or   read_box.ps1 -Image <png>
param([long]$Handle = 0, [string]$Image = "")
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Drawing, System.Runtime.WindowsRuntime
if (-not $Image) {
    Add-Type @"
using System; using System.Runtime.InteropServices;
public class AdvisorWin { [StructLayout(LayoutKind.Sequential)] public struct R { public int L, T, Rr, B; }
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out R r);
 [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint f);
 [DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); }
"@
    [void][AdvisorWin]::SetProcessDPIAware()
    $r = New-Object AdvisorWin+R
    [void][AdvisorWin]::GetWindowRect([IntPtr]$Handle, [ref]$r)
}
$source = if ($Image) { [System.Drawing.Image]::FromFile($Image) } else {
    $b = New-Object System.Drawing.Bitmap(($r.Rr - $r.L), ($r.B - $r.T))
    $g = [System.Drawing.Graphics]::FromImage($b)
    $dc = $g.GetHdc(); [void][AdvisorWin]::PrintWindow([IntPtr]$Handle, $dc, 2); $g.ReleaseHdc($dc); $b
}
$big = New-Object System.Drawing.Bitmap($source, ($source.Width * 3), ($source.Height * 3))          # small UI text reads better enlarged
$file = Join-Path ([System.IO.Path]::GetTempPath()) ("advisor-box-" + [guid]::NewGuid().ToString("N") + ".png")
$big.Save($file)
try {
    [void][Windows.Media.Ocr.OcrEngine, Windows.Media.Ocr, ContentType = WindowsRuntime]
    [void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
    [void][Windows.Storage.StorageFile, Windows.Storage, ContentType = WindowsRuntime]
    [void][Windows.Globalization.Language, Windows.Globalization, ContentType = WindowsRuntime]
    $asTask = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
        $_.Name -eq "AsTask" -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq "IAsyncOperation``1" })[0]
    function Wait-Op($op, [type]$type) { $t = $asTask.MakeGenericMethod($type).Invoke($null, @($op)); [void]$t.Wait(15000); $t.Result }
    $storage = Wait-Op ([Windows.Storage.StorageFile]::GetFileFromPathAsync($file)) ([Windows.Storage.StorageFile])
    $stream = Wait-Op ($storage.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
    $decoder = Wait-Op ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bitmap = Wait-Op ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromLanguage((New-Object Windows.Globalization.Language "en-US"))
    if (-not $engine) { $engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages() }
    (Wait-Op ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])).Text
    $stream.Dispose()
} finally { Remove-Item $file -Force -ErrorAction SilentlyContinue }
