import ctypes as c
lib=c.CDLL('librsvg-2.so.2')
g=c.CDLL('libgdk_pixbuf-2.0.so.0')
lib.rsvg_handle_new_from_file.restype=c.c_void_p
lib.rsvg_handle_get_pixbuf.restype=c.c_void_p
g.gdk_pixbuf_get_pixels.restype=c.c_void_p
previous=0
for i in range(4):
 h=c.c_void_p(lib.rsvg_handle_new_from_file(f'level-{i}.svg'.encode(),None))
 assert h
 p=c.c_void_p(lib.rsvg_handle_get_pixbuf(h))
 assert p and g.gdk_pixbuf_get_width(p)==16 and g.gdk_pixbuf_get_height(p)==16
 a=c.string_at(g.gdk_pixbuf_get_pixels(p),1024)[3::4]
 levels=[max(a[16*y+8] for y in range(j,j+3)) for j in [2,5,8,11]]
 print(i, sum(a), levels)
 assert sum(a)>previous and sum(n>90 for n in levels)==i+1
 previous=sum(a)
