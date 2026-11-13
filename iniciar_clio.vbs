' Sobe o CLIO sem janela de console e abre o navegador em http://127.0.0.1:8795
Set shell = CreateObject("WScript.Shell")
pasta = CreateObject("Scripting.FileSystemObject").GetParentFolderName(WScript.ScriptFullName)
shell.CurrentDirectory = pasta
shell.Run "cmd /c uv run clio", 0, False
