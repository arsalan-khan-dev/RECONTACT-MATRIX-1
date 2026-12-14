from pathlib import Path
from zipfile import ZipFile
import comtypes.client

path = Path(r"c:\Users\Saad\.copilot\chats\43f3219f-df60-4f1c-89d1-d36c3e889293\RECONTACT-MATRIX-1\docs\project-report\ReconTact Matrix Project Report.docx")
with ZipFile(path) as package:
    names = package.namelist()
    document_xml = package.read("word/document.xml")
print("DOCX bytes:", path.stat().st_size)
print("DOCX package entries:", len(names))
print("DOCX opens:", "word/document.xml" in names)
print("Page breaks:", document_xml.count(b'w:type="page"'))

word = comtypes.client.CreateObject("Word.Application", dynamic=True)
word.Visible = False
word.DisplayAlerts = 0
document = word.Documents.Open(str(path), False, True)
document.Fields.Update()
print("DOCX pages:", document.ComputeStatistics(2))
document.Close(False)
word.Quit()
