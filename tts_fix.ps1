# Target standard OneCore source and both the 64-bit & 32-bit (Wow6432Node) SAPI5 destinations
$srcPath  = "HKLM:\SOFTWARE\Microsoft\Speech_OneCore\Voices\Tokens"
$dest64   = "HKLM:\SOFTWARE\Microsoft\Speech\Voices\Tokens"
$dest32   = "HKLM:\SOFTWARE\Wow6432Node\Microsoft\Speech\Voices\Tokens"
$clsidFix = "{CA7C2486-A3D2-4412-98C1-61B30046522E}"

# Loop through every voice file package installed by Windows Update
Get-ChildItem -Path $srcPath | ForEach-Object {
    $origName = $_.PSChildName
    
    # Generate clean generic desktop tokens to bypass legacy SAPI5 parsing loops
    $cleanAlias = $origName
    if ($origName -like "*arEG*" -or $origName -like "*ar-*") { $cleanAlias = "Desktop_OneCore_Arabic_Hoda" }
    elseif ($origName -match "MSTTS_V110_") { $cleanAlias = $origName -replace "MSTTS_V110_", "Desktop_OneCore_" }
    
    foreach ($targetBase in @($dest64, $dest32)) {
        $finalTarget = Join-Path $targetBase $cleanAlias
        
        if (-not (Test-Path -Path $finalTarget)) {
            Write-Host "[+] Activating Voice System Component: $cleanAlias" -ForegroundColor Green
            New-Item -Path $finalTarget -Force | Out-Null
            
            # 1. Clone primary parameters and enforce SAPI5 compliance class definitions
            Copy-ItemProperty -Path $_.PSPath -Destination $finalTarget -Name * -ErrorAction SilentlyContinue
            Set-ItemProperty -Path $finalTarget -Name "CLSID" -Value $clsidFix
            Set-ItemProperty -Path $finalTarget -Name "VoicePath" -Value "HKEY_LOCAL_MACHINE\$srcPath\$origName"
            
            # 2. Mirror deep language profiles and gender classifications
            if (Test-Path -Path "$($_.PSPath)\Attributes") {
                $attrTarget = Join-Path $finalTarget "Attributes"
                New-Item -Path $attrTarget -Force | Out-Null
                Copy-ItemProperty -Path "$($_.PSPath)\Attributes" -Destination $attrTarget -Name * -ErrorAction SilentlyContinue
                
                # Double check specific target locale mapping codes for Arabic indexing
                if ($cleanAlias -like "*Arabic*") {
                    Set-ItemProperty -Path $attrTarget -Name "Language" -Value "401"
                }
            }
        }
    }
}