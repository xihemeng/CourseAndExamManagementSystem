# Office 讲义和定位

上传含表格的 DOCX，检查标题和表格行。上传含隐藏幻灯片的 PPTX，检查隐藏页不会成为证据，后续幻灯片仍使用原页号。试问时点击引文返回该版本中的实际段落。

在 `backend/` 运行 `python -m pytest -q tests/test_rag.py -k 'office or pdf'`。DOCX 使用段落或表格行定位。外链、嵌入对象和隐藏文字会触发隔离。检查提取告警，复杂排版可转为经人工审阅的文字版 PDF。

[本阶段复验](../verification/rag-gate-07.md) · [演示与配置](rag-gate-08.md)
