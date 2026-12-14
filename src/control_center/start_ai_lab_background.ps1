$python = "C:\Users\lucaa\AppData\Local\Programs\Python\Python314\pythonw.exe"

$project = "E:\AI-LAB-Studio"

Start-Process `
-FilePath $python `
-ArgumentList "-m src.control_center" `
-WorkingDirectory $project `
-WindowStyle Hidden `
-Priority BelowNormal