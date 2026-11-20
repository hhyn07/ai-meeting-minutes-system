"""匯出格式。每個格式一個檔案，以 hooks.register_exporter() 登記；資料一律來自 ExportModel（K9）。

基線只有 markdown.py（由 app.baseline 登記）。M11（Word）、M12（PDF）在自己的 plugins/ 檔案登記。
"""
