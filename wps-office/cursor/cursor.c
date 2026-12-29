// WPS 12.1.2.30327, XWayland: substitute only known monochrome cursors.
// Native theme cursors use the Render path and never pass through this hook.
#define _GNU_SOURCE
#include <X11/Xcursor/Xcursor.h>
#include <xcb/render.h>
#include <dlfcn.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

typedef struct {
    uint16_t x, y;
    uint32_t mask;
    const char *names[4];
} Mapping;

// The mask is the FNV-1a fingerprint of the 64x64 one-bit silhouette.
// The two spreadsheet resize cursors have identical hotspots.
static const Mapping mappings[] = {
    {62,  0, 0x2ff4018d, {"right_ptr", "left_ptr", "default"}},
    {16, 30, 0xeae5d975, {"text", "xterm", "ibeam"}},
    {16, 30, 0x1af8f59d, {"text", "xterm", "ibeam"}},
    {30, 22, 0x9f912959, {"text", "xterm", "ibeam"}},
    {14, 12, 0x70056421, {"cell", "plus", "crosshair"}},
    {32, 62, 0x521c98fd, {"down-arrow", "center_ptr", "left_ptr"}},
    {62, 32, 0x57439b25, {"right-arrow", "right_ptr", "left_ptr"}},
    {30, 32, 0x00ea2f65, {"col-resize", "ew-resize", "sb_h_double_arrow"}},
    {30, 32, 0x7333d525, {"row-resize", "ns-resize", "sb_v_double_arrow"}},
};

static int editor(void) {
    char exe[4096];
    ssize_t n = readlink("/proc/self/exe", exe, sizeof(exe)-1);
    if (n <= 0) return 0;
    exe[n] = 0;
    const char prefix[] = "/opt/kingsoft/wps-office/office6/";
    if (strncmp(exe, prefix, sizeof(prefix)-1)) return 0;
    const char *name = exe + sizeof(prefix)-1;
    return !strcmp(name,"wps") || !strcmp(name,"et") || !strcmp(name,"wpp")
        || !strcmp(name,"wpspdf") || !strcmp(name,"wpsoffice");
}

static const Mapping *identify(xcb_connection_t *c, xcb_pixmap_t mask,
                               uint16_t x, uint16_t y) {
    if (!mask || !editor()) return NULL;
    size_t count = sizeof(mappings)/sizeof(*mappings), i = 0;
    while (i < count && (mappings[i].x != x || mappings[i].y != y)) ++i;
    if (i == count) return NULL;
    xcb_get_geometry_reply_t *g = xcb_get_geometry_reply(c, xcb_get_geometry(c,mask),NULL);
    int valid = g && g->depth == 1 && g->width == 64 && g->height == 64;
    free(g);
    if (!valid) return NULL;
    xcb_get_image_reply_t *image = xcb_get_image_reply(c, xcb_get_image(c,
        XCB_IMAGE_FORMAT_Z_PIXMAP,mask,0,0,64,64,1),NULL);
    if (!image || xcb_get_image_data_length(image) != 512) {
        free(image);
        return NULL;
    }
    const uint8_t *data = xcb_get_image_data(image);
    uint32_t hash = 2166136261u;
    for (int j=0; j<512; ++j) hash = (hash ^ data[j]) * 16777619u;
    free(image);
    for (; i<count; ++i)
        if (mappings[i].x == x && mappings[i].y == y && mappings[i].mask == hash)
            return &mappings[i];
    return NULL;
}

static xcb_render_pictformat_t argb_format(xcb_connection_t *c) {
    const xcb_query_extension_reply_t *ext = xcb_get_extension_data(c, &xcb_render_id);
    if (!ext || !ext->present) return 0;
    xcb_render_query_pict_formats_reply_t *formats =
        xcb_render_query_pict_formats_reply(c, xcb_render_query_pict_formats(c), NULL);
    if (!formats) return 0;
    xcb_render_pictformat_t id = 0;
    for (xcb_render_pictforminfo_iterator_t it = xcb_render_query_pict_formats_formats_iterator(formats);
         it.rem; xcb_render_pictforminfo_next(&it)) {
        xcb_render_directformat_t f = it.data->direct;
        if (it.data->type == XCB_RENDER_PICT_TYPE_DIRECT && it.data->depth == 32 &&
            f.alpha_shift == 24 && f.red_shift == 16 && f.green_shift == 8 && f.blue_shift == 0 &&
            f.alpha_mask == 255 && f.red_mask == 255 && f.green_mask == 255 && f.blue_mask == 255) {
            id = it.data->id;
            break;
        }
    }
    free(formats);
    return id;
}

// Use the application's original XID so Qt can cache/free it as usual.
static xcb_void_cookie_t themed(xcb_connection_t *c, xcb_cursor_t id,
                                xcb_render_pictformat_t format, XcursorImage *img) {
    xcb_pixmap_t pix = xcb_generate_id(c);
    xcb_gcontext_t gc = xcb_generate_id(c);
    xcb_render_picture_t picture = xcb_generate_id(c);
    xcb_window_t root = xcb_setup_roots_iterator(xcb_get_setup(c)).data->root;
    xcb_create_pixmap(c,32,pix,root,img->width,img->height);
    xcb_create_gc(c,gc,pix,0,NULL);
    xcb_put_image(c,XCB_IMAGE_FORMAT_Z_PIXMAP,pix,gc,img->width,img->height,
                  0,0,0,32,img->width*img->height*4,(const uint8_t *)img->pixels);
    xcb_render_create_picture(c,picture,pix,format,0,NULL);
    xcb_void_cookie_t result = xcb_render_create_cursor(c,id,picture,img->xhot,img->yhot);
    xcb_render_free_picture(c,picture);
    xcb_free_gc(c,gc);
    xcb_free_pixmap(c,pix);
    return result;
}

xcb_void_cookie_t xcb_create_cursor(xcb_connection_t *c, xcb_cursor_t id,
    xcb_pixmap_t src, xcb_pixmap_t mask, uint16_t r, uint16_t g, uint16_t b,
    uint16_t br, uint16_t bg, uint16_t bb, uint16_t x, uint16_t y) {
    const Mapping *map = identify(c,mask,x,y);
    if (map) {
        const char *size_str = getenv("XCURSOR_SIZE");
        int size = size_str ? atoi(size_str) : 0;
        if (size <= 0 || size > 192) size = 48;
        const char *theme = getenv("XCURSOR_THEME");
        XcursorImage *img = NULL;
        for (int i=0; map->names[i] && !img; ++i)
            img = XcursorLibraryLoadImage(map->names[i],theme,size);
        if (img && img->width && img->height && img->width <= 192 && img->height <= 192 &&
            img->xhot < img->width && img->yhot < img->height) {
            xcb_render_pictformat_t format = argb_format(c);
            if (format) {
                xcb_void_cookie_t result = themed(c,id,format,img);
                XcursorImageDestroy(img);
                return result;
            }
        }
        if (img) XcursorImageDestroy(img);
    }
    __typeof__(&xcb_create_cursor) original = dlsym(RTLD_NEXT, "xcb_create_cursor");
    return original(c,id,src,mask,r,g,b,br,bg,bb,x,y);
}
