# SnowDesktop
Snow Desktop for windows


# Start-up Instructions
Installing a library using pip

```pip install PySide6```

Launch - `cd PathToFolder` `python new_year_snow.py`

- What is the NewYearScript.vbs file used for?

The NewYearScript.vbs file was created to run at startup

- How do I set a script to run at startup?

  Create an environment in the folder containing the script

  ``` python -m venv .venv ```
  
  ``` .venv\scripts\activate ```
  
  ``` pip install PySide6 ```

```
Set WshShell = CreateObject("WScript.Shell")

WshShell.CurrentDirectory = "PathToFolder" ' Enter the path to the folder containing the script

WshShell.Run """PathToFolder\.venv\Scripts\pythonw.exe"" new_year_snow.py", 0, False  ' Replace the text “PathToFolder” with the path to the folder containing the script
```

Press Win + R, type `shell:startup`

Right-click > Create > Shortcut 

In the “Specify the location of the object” field, enter `PathToFolder\NewYearScript.vbs`

**All done! The script will run automatically when Windows starts.**
