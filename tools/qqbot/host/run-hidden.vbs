' run-hidden.vbs -- zero-console-window launcher for scheduled-task / Startup / Run-key carriers.
' Usage: wscript.exe run-hidden.vbs <absolute-path-to-a-.ps1>
'
' Why (2026-11-24): carriers that Execute powershell.exe directly (Task Scheduler with
' InteractiveToken, Startup lnk, HKCU Run key) flash a console window on EVERY trigger --
' -WindowStyle Hidden only hides the window AFTER conhost created it, so a 5-minute
' repetition (CodeBuddyQQHost) or 10-minute one (CodeBuddySessionHub) reads as
' "PowerShell keeps popping up". wscript.exe is a GUI-subsystem binary: the console
' powershell spawns through WScript.Shell.Run(..., 0, True) is BORN hidden -> no flash.
'
' bWaitOnReturn=True keeps the task Running state and MultipleInstances=IgnoreNew
' semantics identical to running powershell.exe directly as the action.
'
' The .ps1 path is a Unicode command-line argument (NOT embedded in this file), so
' projects with CJK paths (0010/0003) work without worrying about the script file
' encoding (wscript reads ANSI/Unicode .vbs, never UTF-8).
'
' Source of truth: this project's tools\qqbot\host\. install-host.ps1 step 1 deploys it
' to %LOCALAPPDATA%\codebuddy-qqbot\ and step 4 registers every carrier through it.
' Manual carrier re-registration MUST go through this vbs too, or the flash returns.
If WScript.Arguments.Count < 1 Then WScript.Quit 1
CreateObject("WScript.Shell").Run _
  "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & WScript.Arguments(0) & """", 0, True
