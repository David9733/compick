"""p2 core patch: DART documents are UTF-8 or EUC-KR (cp949). Decode UTF-8 first, then cp949; never guess silently beyond that."""
def dec(blob):
    try:return blob.decode('utf-8-sig')
    except UnicodeDecodeError:return blob.decode('cp949')
