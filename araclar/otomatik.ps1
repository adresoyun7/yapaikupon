# YapAiKupon verilerini salı ve cuma 21:00'de yenileyen Windows görevini açar veya kapatır.
param([switch]$Kapat)
$ErrorActionPreference = 'Stop'
$ad = 'YapAiKupon Guncelleme'
if ($Kapat) {
    if (Get-ScheduledTask -TaskName $ad -ErrorAction SilentlyContinue) { Unregister-ScheduledTask -TaskName $ad -Confirm:$false }
    'Otomatik güncelleme kapatıldı.'
    return
}
$kok = Split-Path $PSScriptRoot
$python = Join-Path $env:USERPROFILE '.yapaikupon\ortam\Scripts\pythonw.exe'
if (-not (Test-Path $python)) { throw 'Önce Guncelle.bat dosyasını bir kez çalıştır.' }
$is = New-ScheduledTaskAction -Execute $python -Argument '-X utf8 guncelle.py --log' -WorkingDirectory $kok
$zaman = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Tuesday, Friday -At '21:00'
$secenek = @{
    StartWhenAvailable = $true; RunOnlyIfNetworkAvailable = $true; AllowStartIfOnBatteries = $true; DontStopIfGoingOnBatteries = $true
    MultipleInstances = 'IgnoreNew'; ExecutionTimeLimit = New-TimeSpan -Minutes 30; RestartCount = 3; RestartInterval = New-TimeSpan -Minutes 20
}
$ayar = New-ScheduledTaskSettingsSet @secenek
$aciklama = 'YapAiKupon: football-data.co.uk maçlarını indirir, modeli yeniden eğitir.'
Register-ScheduledTask -TaskName $ad -Action $is -Trigger $zaman -Settings $ayar -Description $aciklama -Force | Out-Null
"Otomatik güncelleme açık. Sıradaki çalışma: $((Get-ScheduledTaskInfo -TaskName $ad).NextRunTime)"
