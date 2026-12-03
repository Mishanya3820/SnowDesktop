Set WshShell = CreateObject("WScript.Shell")

WshShell.CurrentDirectory = "D:\NewYearScript"

WshShell.Run """D:\NewYearScript\.venv\Scripts\pythonw.exe"" new_year_snow.py", 0, False
