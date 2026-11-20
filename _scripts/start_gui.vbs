' 隐藏窗口启动本地页面（不抢前台焦点）
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
base = fso.GetParentFolderName(fso.GetParentFolderName(WScript.ScriptFullName))
sh.CurrentDirectory = base
sh.Run "pythonw -m memorydepot serve --port 8765 --open", 0, False
