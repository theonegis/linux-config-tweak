/* A disposable X11 window and a virtual pointer for the nested Hyprland check. */
#define _POSIX_C_SOURCE 200809L
#include <linux/input-event-codes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <wayland-client.h>
#include <xcb/xcb.h>

/* Version 1 of wlr-virtual-pointer-unstable-v1. Only these requests are used. */
static const struct wl_message pointer_requests[] = {
    [1] = {"motion_absolute", "uuuuu", NULL},
    [2] = {"button", "uuu", NULL},
    [4] = {"frame", "", NULL},
};
static const struct wl_interface pointer_interface = {
    "zwlr_virtual_pointer_v1", 1, 5, pointer_requests, 0, NULL,
};
static const struct wl_interface *manager_arguments[] = {&wl_seat_interface, &pointer_interface};
static const struct wl_message manager_requests[] = {
    {"create_virtual_pointer", "?on", manager_arguments},
};
static const struct wl_interface manager_interface = {
    "zwlr_virtual_pointer_manager_v1", 1, 1, manager_requests, 0, NULL,
};

static void global_added(void *data, struct wl_registry *registry, uint32_t name,
                         const char *interface, uint32_t version)
{
    (void)version;
    if (strcmp(interface, manager_interface.name) == 0)
        *(struct wl_proxy **)data = wl_registry_bind(registry, name, &manager_interface, 1);
}

static void global_removed(void *data, struct wl_registry *registry, uint32_t name)
{
    (void)data;
    (void)registry;
    (void)name;
}

static uint32_t now_ms(void)
{
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return (uint32_t)((uint64_t)time.tv_sec * 1000 + time.tv_nsec / 1000000);
}

static int pointer_input(unsigned int width, unsigned int height)
{
    struct wl_display *display = wl_display_connect(NULL);
    if (!display) {
        fputs("Cannot connect the probe pointer to Wayland.\n", stderr);
        return 1;
    }
    const struct wl_registry_listener listener = {global_added, global_removed};
    struct wl_registry *registry = wl_display_get_registry(display);
    struct wl_proxy *manager = NULL;
    wl_registry_add_listener(registry, &listener, &manager);
    if (wl_display_roundtrip(display) < 0 || !manager) {
        fputs("Nested compositor has no virtual pointer protocol.\n", stderr);
        wl_display_disconnect(display);
        return 1;
    }
    struct wl_proxy *pointer = wl_proxy_marshal_flags(manager, 0, &pointer_interface, 1, 0, NULL, NULL);
    char line[80];
    unsigned int x, y, button;
    int status = 0;
    while (fgets(line, sizeof(line), stdin)) {
        if (sscanf(line, "move %u %u", &x, &y) == 2 && x < width && y < height)
            wl_proxy_marshal(pointer, 1, now_ms(), x, y, width, height);
        else if (sscanf(line, "button %u", &button) == 1 && button <= 1)
            wl_proxy_marshal(pointer, 2, now_ms(), BTN_LEFT, button);
        else {
            status = 2;
            break;
        }
        wl_proxy_marshal(pointer, 4);
        if (wl_display_roundtrip(display) < 0) {
            status = 1;
            break;
        }
        puts("ok");
        fflush(stdout);
    }
    wl_display_disconnect(display);
    return status;
}

static void paint(xcb_connection_t *connection, xcb_window_t window, xcb_gcontext_t gc,
                  uint16_t width, uint16_t height, const uint32_t inset[4])
{
    const uint32_t frame_color = 0xff00ff, body_color = 0x40c8f0;
    const xcb_rectangle_t frame = {0, 0, width, height};
    xcb_change_gc(connection, gc, XCB_GC_FOREGROUND, &frame_color);
    xcb_poly_fill_rectangle(connection, window, gc, 1, &frame);
    if (width > inset[0] + inset[1] && height > inset[2] + inset[3]) {
        const xcb_rectangle_t body = {
            inset[0], inset[2], width - inset[0] - inset[1], height - inset[2] - inset[3],
        };
        xcb_change_gc(connection, gc, XCB_GC_FOREGROUND, &body_color);
        xcb_poly_fill_rectangle(connection, window, gc, 1, &body);
    }
    xcb_flush(connection);
}

static int x11_window(const char *mode)
{
    const int alpha_dialog = strcmp(mode, "alpha-dialog") == 0;
    const int dialog = alpha_dialog || strcmp(mode, "opaque-dialog") == 0;
    const int request_on_press = strcmp(mode, "request") == 0;
    const int office_frame = strcmp(mode, "office-frame") == 0;
    const int declared_frame = office_frame || strcmp(mode, "declared-frame") == 0;
    const int frame_probe = declared_frame || strcmp(mode, "undeclared-frame") == 0;
    const uint32_t declared_inset[] = {13, 17, 21, 25};
    const uint32_t wps_inset[] = {10, 10, 10, 10};
    int screen_number;
    xcb_connection_t *connection = xcb_connect(NULL, &screen_number);
    if (xcb_connection_has_error(connection)) {
        fputs("Cannot open the nested XWayland display.\n", stderr);
        xcb_disconnect(connection);
        return 1;
    }
    xcb_screen_iterator_t screens = xcb_setup_roots_iterator(xcb_get_setup(connection));
    for (int i = 0; i < screen_number; i++)
        xcb_screen_next(&screens);
    const xcb_screen_t *screen = screens.data;
    const xcb_window_t window = xcb_generate_id(connection);
    const xcb_gcontext_t gc = xcb_generate_id(connection);
    uint16_t width = dialog ? 240 : 580, height = dialog ? 150 : 360;
    xcb_visualid_t visual = screen->root_visual;
    xcb_colormap_t colormap = screen->default_colormap;
    if (alpha_dialog) {
        xcb_depth_iterator_t depths = xcb_screen_allowed_depths_iterator(screen);
        while (depths.rem && depths.data->depth != 32)
            xcb_depth_next(&depths);
        if (!depths.rem || !depths.data->visuals_len) {
            xcb_disconnect(connection);
            return 1;
        }
        visual = xcb_depth_visuals(depths.data)->visual_id;
        colormap = xcb_generate_id(connection);
        xcb_create_colormap(connection, XCB_COLORMAP_ALLOC_NONE, colormap, screen->root, visual);
    }
    const uint32_t attrs[] = {alpha_dialog ? 0 : 0xff00ff, 0,
        XCB_EVENT_MASK_EXPOSURE | XCB_EVENT_MASK_STRUCTURE_NOTIFY | XCB_EVENT_MASK_BUTTON_PRESS, colormap};
    xcb_create_window(connection, alpha_dialog ? 32 : XCB_COPY_FROM_PARENT, window, screen->root, 0, 0,
                      width, height, 0, XCB_WINDOW_CLASS_INPUT_OUTPUT, visual,
                      XCB_CW_BACK_PIXEL | XCB_CW_BORDER_PIXEL | XCB_CW_EVENT_MASK | XCB_CW_COLORMAP, attrs);
    static const char wps_class[] = "wpsoffice\0wpsoffice";
    static const char frame_class[] = "nwc-frame-probe\0nwc-frame-probe";
    static const char office_class[] = "DesktopEditors\0ONLYOFFICE";
    static const char dialog_class[] = "nwc-popup-probe\0nwc-popup-probe";
    const char *title = dialog ? "nwc-popup-probe" : frame_probe ? "nwc-frame-probe" : "nwc-wps-probe";
    const char *wm_class = dialog ? dialog_class : office_frame ? office_class : frame_probe ? frame_class : wps_class;
    const size_t wm_class_size = dialog ? sizeof(dialog_class) :
        office_frame ? sizeof(office_class) : frame_probe ? sizeof(frame_class) : sizeof(wps_class);
    xcb_change_property(connection, XCB_PROP_MODE_REPLACE, window, XCB_ATOM_WM_CLASS, XCB_ATOM_STRING,
                        8, wm_class_size, wm_class);
    xcb_change_property(connection, XCB_PROP_MODE_REPLACE, window, XCB_ATOM_WM_NAME, XCB_ATOM_STRING,
                        8, strlen(title), title);
    if (dialog) {
        static const char type_name[] = "_NET_WM_WINDOW_TYPE";
        static const char dialog_name[] = "_NET_WM_WINDOW_TYPE_DIALOG";
        xcb_intern_atom_reply_t *type = xcb_intern_atom_reply(connection,
            xcb_intern_atom(connection, 0, sizeof(type_name) - 1, type_name), NULL);
        xcb_intern_atom_reply_t *value = xcb_intern_atom_reply(connection,
            xcb_intern_atom(connection, 0, sizeof(dialog_name) - 1, dialog_name), NULL);
        if (type && value)
            xcb_change_property(connection, XCB_PROP_MODE_REPLACE, window, type->atom,
                                XCB_ATOM_ATOM, 32, 1, &value->atom);
        free(type);
        free(value);
    }
    if (declared_frame) {
        const char name[] = "_GTK_FRAME_EXTENTS";
        xcb_intern_atom_reply_t *extents = xcb_intern_atom_reply(connection,
            xcb_intern_atom(connection, 0, strlen(name), name), NULL);
        if (!extents) {
            xcb_disconnect(connection);
            return 1;
        }
        xcb_change_property(connection, XCB_PROP_MODE_REPLACE, window, extents->atom,
                            XCB_ATOM_CARDINAL, 32, 4, declared_inset);
        free(extents);
    }
    xcb_create_gc(connection, gc, window, 0, NULL);
    const char move_name[] = "_NET_WM_MOVERESIZE";
    xcb_intern_atom_reply_t *reply = xcb_intern_atom_reply(connection,
        xcb_intern_atom(connection, 0, strlen(move_name), move_name), NULL);
    if (!reply) {
        xcb_disconnect(connection);
        return 1;
    }
    const xcb_atom_t move_atom = reply->atom;
    free(reply);
    xcb_map_window(connection, window);
    xcb_flush(connection);

    xcb_generic_event_t *event;
    while ((event = xcb_wait_for_event(connection))) {
        const uint8_t type = event->response_type & 0x7f;
        if (type == XCB_CONFIGURE_NOTIFY) {
            const xcb_configure_notify_event_t *size = (const void *)event;
            width = size->width;
            height = size->height;
        }
        if (type == XCB_EXPOSE || type == XCB_CONFIGURE_NOTIFY) {
            if (dialog) {
                const uint32_t color = 0xff40c8f0;
                const xcb_rectangle_t rects[] = {{2, 0, width - 4, height}, {0, 2, width, height - 4}};
                xcb_change_gc(connection, gc, XCB_GC_FOREGROUND, &color);
                if (alpha_dialog)
                    xcb_poly_fill_rectangle(connection, window, gc, 2, rects);
                else {
                    const xcb_rectangle_t rect = {0, 0, width, height};
                    xcb_poly_fill_rectangle(connection, window, gc, 1, &rect);
                }
                xcb_flush(connection);
            } else
                paint(connection, window, gc, width, height, frame_probe ? declared_inset : wps_inset);
        }
        if (type == XCB_BUTTON_PRESS && request_on_press) {
            const xcb_button_press_event_t *button = (const void *)event;
            const xcb_client_message_event_t move = {
                .response_type = XCB_CLIENT_MESSAGE, .format = 32, .window = window, .type = move_atom,
                .data.data32 = {(uint32_t)button->root_x, (uint32_t)button->root_y, 8, 1, 1},
            };
            xcb_send_event(connection, 0, screen->root,
                           XCB_EVENT_MASK_SUBSTRUCTURE_REDIRECT | XCB_EVENT_MASK_SUBSTRUCTURE_NOTIFY,
                           (const char *)&move);
            xcb_flush(connection);
            puts("sent _NET_WM_MOVERESIZE");
            fflush(stdout);
        }
        free(event);
    }
    xcb_disconnect(connection);
    return 1;
}

int main(int argc, char **argv)
{
    if (argc == 3 && strcmp(argv[1], "window") == 0)
        return x11_window(argv[2]);
    if (argc == 4 && strcmp(argv[1], "pointer") == 0)
        return pointer_input((unsigned int)strtoul(argv[2], NULL, 10),
                             (unsigned int)strtoul(argv[3], NULL, 10));
    return 2;
}
