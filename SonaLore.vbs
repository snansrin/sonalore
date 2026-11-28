Option Explicit
Dim fs, shell, root, pythonw, command, shortcut, link, desktop, wscriptPath
Set fs = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
root = fs.GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = root
wscriptPath = shell.ExpandEnvironmentStrings("%SystemRoot%") & "\System32\wscript.exe"
' The shortcut remains valid through every GitHub update.
On Error Resume Next
desktop = shell.SpecialFolders("Desktop")
If WScript.Arguments.Count = 2 Then
    If WScript.Arguments(0) = "--shortcut-only" Then desktop = WScript.Arguments(1)
End If
If Len(desktop) > 0 Then
    link = desktop & "\SonaLore Studio.lnk"
    Set shortcut = shell.CreateShortcut(link)
    shortcut.TargetPath = wscriptPath
    shortcut.Arguments = Chr(34) & root & "\SonaLore.vbs" & Chr(34)
    shortcut.WorkingDirectory = root
    shortcut.Description = "SonaLore Studio"
    shortcut.IconLocation = root & "\SonaLore-quill-v4.ico,0"
    shortcut.Save
    If Err.Number = 0 Then shell.Environment("Process").Item("SONALORE_SHORTCUT_ICON") = "SonaLore-quill-v4.ico"
End If
Err.Clear
On Error GoTo 0
If WScript.Arguments.Count > 0 Then
    If WScript.Arguments(0) = "--shortcut-only" Then
        If fs.FileExists(link) Then WScript.Quit 0
        WScript.Quit 1
    End If
End If
pythonw = root & "\.venv\Scripts\pythonw.exe"
If fs.FileExists(pythonw) Then
    command = Chr(34) & pythonw & Chr(34)
Else
    command = "pyw -3"
End If
command = command & " " & Chr(34) & root & "\scripts\windows_start.py" & Chr(34)
On Error Resume Next
shell.Run command, 1, False
If Err.Number <> 0 Then
    Err.Clear
    shell.Run "pythonw.exe " & Chr(34) & root & "\scripts\windows_start.py" & Chr(34), 1, False
    If Err.Number <> 0 Then MsgBox "Python 3.10+ / pythonw.exe not found. Install Python and try again.", 16, "SonaLore Studio"
End If
On Error GoTo 0
