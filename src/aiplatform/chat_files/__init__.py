"""Files the Owner attaches to a chat message (spec v2 section 21).

A file stays on the Mac and may have been written by a stranger, so no lead ever sees its words.
Code takes the text out (`extract`, with PDFs in a child process, `pdf_child`), and a model call
without tools reads it into checked fields (`read`).
"""
