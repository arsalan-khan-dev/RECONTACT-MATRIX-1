import comtypes.client

path = r"c:\Users\Saad\.copilot\chats\43f3219f-df60-4f1c-89d1-d36c3e889293\RECONTACT-MATRIX-1\docs\project-report\ReconTact_Matrix_Technical_Project_Report.docx"
word = comtypes.client.CreateObject("Word.Application", dynamic=True)
word.Visible = False
word.DisplayAlerts = 0
document = word.Documents.Open(path, False, True)
print("DOCX computed pages:", document.ComputeStatistics(2))
document.Close(False)
word.Quit()
