"""A Sunday's service description, read into plain data (design section 4.4).

``description`` reads the text; ``songs`` finds each song's folder, song source and any
existing chart; ``resolve`` joins the two and names the combined files and the shortcuts;
``shortcuts`` makes and reads the song folder shortcuts (``.lnk``). Nothing here writes a
file: the ``sheets service`` command hands the shortcut bytes to the file-safety layer.
"""
