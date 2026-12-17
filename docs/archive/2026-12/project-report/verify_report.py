from pathlib import Path
from zipfile import ZipFile
from pypdf import PdfReader

out = Path(r"c:\Users\Saad\.copilot\chats\43f3219f-df60-4f1c-89d1-d36c3e889293\RECONTACT-MATRIX-1\docs\project-report")
pdf_path = out / "ReconTact_Matrix_Technical_Project_Report.pdf"
docx_path = out / "ReconTact_Matrix_Technical_Project_Report.docx"

reader = PdfReader(str(pdf_path))
with ZipFile(docx_path) as package:
    names = package.namelist()
    document_xml = package.read("word/document.xml")

print("PDF pages:", len(reader.pages))
print("DOCX bytes:", docx_path.stat().st_size)
print("PDF bytes:", pdf_path.stat().st_size)
print("DOCX package entries:", len(names))
print("DOCX opens:", "word/document.xml" in names)
print("DOCX explicit page breaks:", document_xml.count(b'w:type="page"'))
print("PDF title text:", (reader.pages[0].extract_text() or "")[:160].replace("\n", " "))
