#include "ipc.h"

#include <dlfcn.h>
#include <libinput.h>
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wlr/backend/libinput.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_session_lock_v1.h>

static __typeof__(&wl_signal_emit_mutable) emit;
static struct wl_event_loop *event_loop;
static struct wlr_cursor *cursor;
static bool locked, watching_lock;

enum route { IDLE, SUPPRESS, PENDING, ORIGINAL, SCROLLING, STACKING };
enum axis { UNDECIDED, HORIZONTAL, VERTICAL };

static struct {
    enum route route;
    enum axis axis;
    struct ipc_request *request;
    struct wlr_pointer_swipe_begin_event begin;
    struct wlr_pointer_swipe_update_event buffered;
    struct wlr_pointer_swipe_end_event end;
    struct wl_listener device_destroy;
    bool has_update, has_end;
    uint32_t last_time;
    int workspace_direction;
    double x, y;
} swipe;

#define REAL(symbol) ((__typeof__(&symbol))dlsym(RTLD_NEXT, #symbol))
#define OPEN_LAUNCHER "{\"cmd\":\"action\",\"action\":\"spawn\",\"command\":\"noctalia msg panel-open launcher\"}"
#define CLOSE_LAUNCHER "{\"cmd\":\"action\",\"action\":\"spawn\",\"command\":\"noctalia msg panel-close launcher\"}"

__attribute__((constructor)) static void initialize(void)
{
    emit = REAL(wl_signal_emit_mutable);
    if (getenv("UMBRIEL_GESTURE_PRELOAD")) {
        unsetenv("LD_PRELOAD");
        unsetenv("UMBRIEL_GESTURE_PRELOAD");
    }
}

struct wl_display *wl_display_create(void)
{
    struct wl_display *display = REAL(wl_display_create)();
    if (display)
        event_loop = wl_display_get_event_loop(display);
    return display;
}

static void clear_swipe(void)
{
    ipc_cancel(swipe.request);
    if (swipe.device_destroy.notify)
        wl_list_remove(&swipe.device_destroy.link);
    memset(&swipe, 0, sizeof(swipe));
}

static void cancel_swipe(uint32_t time)
{
    if (swipe.route == ORIGINAL || swipe.route == SCROLLING || swipe.route == STACKING) {
        struct wlr_pointer_swipe_end_event end = {
            .pointer = swipe.begin.pointer, .time_msec = time, .cancelled = true,
        };
        emit(&cursor->events.swipe_end, &end);
    }
    clear_swipe();
}

struct wlr_cursor *wlr_cursor_create(void)
{
    struct wlr_cursor *created = REAL(wlr_cursor_create)();
    if (!cursor && created) {
        cursor = created;
        fputs("umbriel-gestures: swipe routing loaded\n", stderr);
    }
    return created;
}

void wlr_cursor_destroy(struct wlr_cursor *destroyed)
{
    if (destroyed == cursor) {
        clear_swipe();
        cursor = NULL;
    }
    REAL(wlr_cursor_destroy)(destroyed);
}

struct libinput_event *libinput_get_event(struct libinput *input)
{
    static __typeof__(&libinput_get_event) next_event;
    if (!next_event)
        next_event = REAL(libinput_get_event);
    struct libinput_event *event = next_event(input);
    if (event && libinput_event_get_type(event) == LIBINPUT_EVENT_DEVICE_ADDED) {
        struct libinput_device *device = libinput_event_get_device(event);
        if (libinput_device_config_3fg_drag_get_finger_count(device) >= 3 &&
            libinput_device_config_3fg_drag_set_enabled(device, LIBINPUT_CONFIG_3FG_DRAG_ENABLED_3FG) ==
                LIBINPUT_CONFIG_STATUS_SUCCESS) {
            fprintf(stderr, "umbriel-gestures: three-finger drag enabled on %s\n", libinput_device_get_name(device));
        }
    }
    return event;
}

static void on_unlock(struct wl_listener *listener, void *data)
{
    (void)listener;
    (void)data;
    locked = false;
}

static struct wl_listener unlock_listener = {.notify = on_unlock};

static void on_lock_destroy(struct wl_listener *listener, void *data)
{
    (void)data;
    wl_list_remove(&listener->link);
    wl_list_remove(&unlock_listener.link);
    // A lock client can disappear while Umbriel keeps the session locked.
    watching_lock = false;
}

static struct wl_listener lock_destroy_listener = {.notify = on_lock_destroy};

static void on_new_lock(struct wl_listener *listener, void *data)
{
    (void)listener;
    struct wlr_session_lock_v1 *lock = data;
    if (watching_lock)
        return;
    watching_lock = locked = true;
    wl_signal_add(&lock->events.unlock, &unlock_listener);
    wl_signal_add(&lock->events.destroy, &lock_destroy_listener);
    if (swipe.route != IDLE) {
        cancel_swipe(swipe.last_time);
        swipe.route = SUPPRESS;
    }
}

static struct wl_listener new_lock_listener = {.notify = on_new_lock};

static void on_lock_manager_destroy(struct wl_listener *listener, void *data)
{
    (void)data;
    wl_list_remove(&listener->link);
    wl_list_remove(&new_lock_listener.link);
}

static struct wl_listener lock_manager_destroy_listener = {.notify = on_lock_manager_destroy};

struct wlr_session_lock_manager_v1 *wlr_session_lock_manager_v1_create(struct wl_display *display)
{
    struct wlr_session_lock_manager_v1 *manager = REAL(wlr_session_lock_manager_v1_create)(display);
    if (manager) {
        wl_signal_add(&manager->events.new_lock, &new_lock_listener);
        wl_signal_add(&manager->events.destroy, &lock_manager_destroy_listener);
    }
    return manager;
}

static struct json_object *property(struct json_object *object, const char *name)
{
    struct json_object *value = NULL;
    json_object_object_get_ex(object, name, &value);
    return value;
}

struct minimize_batch {
    struct json_object *windows;
    size_t index;
};

static void minimize_next(struct json_object *reply, void *data)
{
    struct minimize_batch *batch = data;
    while (reply && !locked && batch->index < json_object_array_length(batch->windows)) {
        struct json_object *window = json_object_array_get_idx(batch->windows, batch->index++);
        const char *id = json_object_get_string(property(window, "id"));
        if (!id || !json_object_get_boolean(property(window, "minimizable")) ||
            json_object_get_boolean(property(window, "minimized")))
            continue;
        struct json_object *request = json_object_new_object();
        json_object_object_add(request, "cmd", json_object_new_string("action"));
        json_object_object_add(request, "action", json_object_new_string("window-minimize"));
        json_object_object_add(request, "window", json_object_new_string(id));
        struct ipc_request *sent = ipc_send(event_loop, json_object_to_json_string(request), minimize_next, batch);
        json_object_put(request);
        if (sent)
            return;
        break;
    }
    json_object_put(batch->windows);
    free(batch);
}

static void minimize_windows(struct json_object *reply, void *data)
{
    (void)data;
    struct json_object *windows = property(reply, "ok");
    if (locked || !json_object_is_type(windows, json_type_array))
        return;
    struct minimize_batch *batch = calloc(1, sizeof(*batch));
    if (!batch)
        return;
    batch->windows = json_object_get(windows);
    minimize_next(reply, batch);
}

static void send_update(struct wlr_pointer_swipe_update_event event)
{
    if (swipe.route == STACKING) {
        swipe.x += event.dx;
        swipe.y += event.dy;
        if (swipe.axis == UNDECIDED) {
            if (fmax(fabs(swipe.x), fabs(swipe.y)) < 12.0)
                return;
            swipe.axis = fabs(swipe.x) > fabs(swipe.y) ? HORIZONTAL : VERTICAL;
            event.dx = swipe.x;
        }
        if (swipe.axis == VERTICAL)
            return;
        // Hyprland with workspace_swipe_invert=false goes next on positive X.
        // Umbriel's vertical slide goes next on negative Y with natural scroll.
        event.dy = -event.dx * swipe.workspace_direction;
        event.dx = 0;
    }
    if (swipe.route != ORIGINAL)
        event.fingers = 3;
    emit(&cursor->events.swipe_update, &event);
}

static void finish_swipe(struct wlr_pointer_swipe_end_event *event)
{
    if (swipe.route != SUPPRESS)
        emit(&cursor->events.swipe_end, event);
    if (!locked && !event->cancelled && swipe.route == STACKING && swipe.axis == VERTICAL) {
        if (swipe.y <= -35.0) {
            ipc_send(event_loop, OPEN_LAUNCHER, NULL, NULL);
        } else if (swipe.y >= 35.0) {
            ipc_send(event_loop, CLOSE_LAUNCHER, NULL, NULL);
            ipc_send(event_loop, "{\"cmd\":\"windows\"}", minimize_windows, NULL);
        }
    }
    clear_swipe();
}

static void route_workspaces(struct json_object *reply, void *data)
{
    (void)data;
    swipe.request = NULL;
    swipe.route = ORIGINAL;
    struct json_object *workspaces = property(reply, "ok");
    if (json_object_is_type(workspaces, json_type_array)) {
        for (size_t index = 0; index < json_object_array_length(workspaces); ++index) {
            struct json_object *workspace = json_object_array_get_idx(workspaces, index);
            if (!json_object_get_boolean(property(workspace, "focused")))
                continue;
            const char *layout = json_object_get_string(property(workspace, "layout"));
            if (layout && strcmp(layout, "stacking") == 0)
                swipe.route = STACKING;
            else if (layout && strcmp(layout, "scrolling") == 0)
                swipe.route = SCROLLING;
            break;
        }
    }
    if (swipe.route != ORIGINAL)
        swipe.begin.fingers = 3;
    swipe.workspace_direction = 1;
    struct wlr_pointer *pointer = swipe.begin.pointer;
    if (swipe.route == STACKING && pointer && wlr_input_device_is_libinput(&pointer->base)) {
        struct libinput_device *device = wlr_libinput_get_device_handle(&pointer->base);
        if (device && libinput_device_config_scroll_has_natural_scroll(device) &&
            !libinput_device_config_scroll_get_natural_scroll_enabled(device))
            swipe.workspace_direction = -1;
    }
    emit(&cursor->events.swipe_begin, &swipe.begin);
    if (swipe.has_update)
        send_update(swipe.buffered);
    if (swipe.has_end)
        finish_swipe(&swipe.end);
}

static void on_device_destroy(struct wl_listener *listener, void *data)
{
    (void)listener;
    (void)data;
    cancel_swipe(swipe.last_time);
}

static void begin_swipe(struct wlr_pointer_swipe_begin_event *event)
{
    cancel_swipe(event->time_msec);
    if (event->fingers != 3 && event->fingers != 4) {
        emit(&cursor->events.swipe_begin, event);
        return;
    }
    swipe.begin = *event;
    swipe.last_time = event->time_msec;
    if (event->pointer) {
        swipe.device_destroy.notify = on_device_destroy;
        wl_signal_add(&event->pointer->base.events.destroy, &swipe.device_destroy);
    }
    if (event->fingers == 3 || locked) {
        swipe.route = SUPPRESS;
        return;
    }
    swipe.route = PENDING;
    swipe.request = ipc_send(event_loop, "{\"cmd\":\"workspaces\"}", route_workspaces, NULL);
    if (!swipe.request)
        route_workspaces(NULL, NULL);
}

void wl_signal_emit_mutable(struct wl_signal *signal, void *data)
{
    if (cursor && signal == &cursor->events.swipe_begin) {
        begin_swipe(data);
    } else if (cursor && swipe.route != IDLE && signal == &cursor->events.swipe_update) {
        struct wlr_pointer_swipe_update_event *event = data;
        swipe.last_time = event->time_msec;
        if (swipe.route == PENDING) {
            double x = swipe.buffered.dx + event->dx;
            double y = swipe.buffered.dy + event->dy;
            swipe.buffered = *event;
            swipe.buffered.dx = x;
            swipe.buffered.dy = y;
            swipe.has_update = true;
        } else if (swipe.route != SUPPRESS) {
            send_update(*event);
        }
    } else if (cursor && swipe.route != IDLE && signal == &cursor->events.swipe_end) {
        if (swipe.route == PENDING) {
            swipe.end = *(struct wlr_pointer_swipe_end_event *)data;
            swipe.has_end = true;
        } else {
            finish_swipe(data);
        }
    } else {
        emit(signal, data);
    }
}
