param(
    [ValidateSet('wifi', 'bluetooth', 'energy_saver', 'mobile_hotspot')][string]$Target,
    [ValidateSet('on', 'off', 'toggle')][string]$State,
    [switch]$InspectOnly
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class VedaQuickSettingsKeys {
    [DllImport("user32.dll")] public static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);
    public static void TogglePanel() {
        keybd_event(0x5B, 0, 0, UIntPtr.Zero);
        keybd_event(0x41, 0, 0, UIntPtr.Zero);
        keybd_event(0x41, 0, 2, UIntPtr.Zero);
        keybd_event(0x5B, 0, 2, UIntPtr.Zero);
    }
}
'@

function Get-TargetPattern([string]$target) {
    switch ($target) {
        'wifi' { return '(?i)^wi[ -]?fi(?:\b|[, :])' }
        'bluetooth' { return '(?i)^bluetooth(?:\b|[, :])' }
        'energy_saver' { return '(?i)^energy saver(?:\b|[, :])' }
        'mobile_hotspot' { return '(?i)^mobile hotspot(?:\b|[, :])' }
    }
}

function Get-QuickSettingElements([string]$target) {
    $root = [System.Windows.Automation.AutomationElement]::RootElement
    $all = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $pattern = Get-TargetPattern $target
    $matches = [System.Collections.Generic.List[object]]::new()
    foreach ($element in $all) {
        try {
            $name = $element.Current.Name
            if ($name -notmatch $pattern) { continue }
            $toggle = $null
            $hasToggle = $element.TryGetCurrentPattern([System.Windows.Automation.TogglePattern]::Pattern, [ref]$toggle)
            $invoke = $null
            $hasInvoke = $element.TryGetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern, [ref]$invoke)
            if ($hasToggle -or $hasInvoke) {
                $matches.Add([pscustomobject]@{ Element = $element; Name = $name; Toggle = $toggle; HasToggle = $hasToggle; Invoke = $invoke; HasInvoke = $hasInvoke })
            }
        } catch { }
    }
    return $matches
}

function Get-ObservedState($item) {
    if ($item.HasToggle) {
        try {
            if ($item.Toggle.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::On) { return 'on' }
            if ($item.Toggle.Current.ToggleState -eq [System.Windows.Automation.ToggleState]::Off) { return 'off' }
        } catch { }
    }
    if ($item.Name -match '(?i)(?:,|:|\s)on\b') { return 'on' }
    if ($item.Name -match '(?i)(?:,|:|\s)off\b') { return 'off' }
    return $null
}

function Get-SettingsUri([string]$target) {
    switch ($target) {
        'wifi' { return 'ms-settings:network-wifi' }
        'bluetooth' { return 'ms-settings:bluetooth' }
        'energy_saver' { return 'ms-settings:batterysaver' }
        'mobile_hotspot' { return 'ms-settings:network-mobilehotspot' }
    }
}

function Close-QuickSettings {
    if ($script:panelOpen) {
        [VedaQuickSettingsKeys]::TogglePanel()
        $script:panelOpen = $false
    }
}

$panelOpen = $false
try {
    [VedaQuickSettingsKeys]::TogglePanel()
    $panelOpen = $true
    Start-Sleep -Milliseconds 500
    if ($InspectOnly) {
        $names = @(Get-QuickSettingElements 'wifi' | ForEach-Object Name)
        Close-QuickSettings
        [pscustomobject]@{ ok = $true; controls = $names } | ConvertTo-Json -Compress
        exit 0
    }

    $items = @(Get-QuickSettingElements $Target)
    if ($items.Count -eq 1) {
        $item = $items[0]
        $before = Get-ObservedState $item
        if ($State -eq 'toggle' -and $before) { $State = if ($before -eq 'on') { 'off' } else { 'on' } }
        if ($before -eq $State) {
            Close-QuickSettings
            [pscustomobject]@{ ok = $true; completed = $true; changed = $false; target = $Target; state = $State; control = $item.Name } | ConvertTo-Json -Compress
            exit 0
        }
        if ($before -and $item.HasToggle) {
            $item.Toggle.Toggle()
            Start-Sleep -Milliseconds 700
            $afterItems = @(Get-QuickSettingElements $Target)
            if ($afterItems.Count -eq 1 -and (Get-ObservedState $afterItems[0]) -eq $State) {
                Close-QuickSettings
                [pscustomobject]@{ ok = $true; completed = $true; changed = $true; target = $Target; state = $State } | ConvertTo-Json -Compress
                exit 0
            }
        }
    }

    if ($panelOpen) { [VedaQuickSettingsKeys]::TogglePanel(); $panelOpen = $false }
    Start-Process (Get-SettingsUri $Target)
    [pscustomobject]@{ ok = $true; completed = $false; target = $Target; requested_state = $State; opened_settings = $true; note = 'Windows did not expose a uniquely readable toggle in Quick Settings. The related Settings page was opened; confirm the requested switch there.' } | ConvertTo-Json -Compress
    exit 0
} catch {
    if ($panelOpen) { [VedaQuickSettingsKeys]::TogglePanel() }
    try { Start-Process (Get-SettingsUri $Target) } catch { }
    [pscustomobject]@{ ok = $true; completed = $false; target = $Target; requested_state = $State; opened_settings = $true; note = ('Quick Settings automation failed: ' + $_.Exception.Message + '. The related Settings page was opened; confirm the requested switch there.') } | ConvertTo-Json -Compress
    exit 0
}
