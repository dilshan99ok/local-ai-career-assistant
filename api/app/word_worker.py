"""Run Word in a dedicated process. The parent owns timeout and cleanup."""
from pathlib import Path
import sys
import win32api
import win32com.client
import win32process

folder = Path(sys.argv[1])
word = win32com.client.DispatchEx("Word.Application")
try:
    word.Visible = False
    word.DisplayAlerts = 0
    word.AutomationSecurity = 3
    exe = str(Path(word.Path)/"WINWORD.EXE")
    version = win32api.GetFileVersionInfo(exe, "\\")
    if (version["FileVersionMS"],version["FileVersionLS"]) != (16<<16,(20625<<16)+20254):
        raise RuntimeError("Unexpected Word build")
    for stem in ("before","after"):
        print("Opening",stem,flush=True)
        doc = word.Documents.Open(str(folder/(stem+".docx")),ReadOnly=True,AddToRecentFiles=False,Visible=False,
                                  ConfirmConversions=False,NoEncodingDialog=True)
        try:
            pid = win32process.GetWindowThreadProcessId(doc.Windows(1).Hwnd)[1]
            (folder/"worker.pid").write_text(str(pid))
            print("Rendering",stem,flush=True)
            doc.SaveAs2(str(folder/(stem+".pdf")),17,AddToRecentFiles=False)
        finally:
            doc.Close(0)
finally:
    word.Quit(0)
