#include "ipc.h"

#include <dlfcn.h>
#include <libinput.h>
#include <math.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_session_lock_v1.h>

static __typeof__(&wl_signal_emit_mutable) emit;
static struct wl_event_loop *event_loop;
static struct wlr_cursor *cursor;
static bool locked, watching_lock;

enum route { IDLE, SUPPRESS, FOUR_FINGER };
enum axis { UNDECIDED, HORIZONTAL, VERTICAL };

static struct {
    enum route route;
    enum axis axis;
    struct wlr_pointer_swipe_begin_event begin;
    struct wl_listener device_destroy;
    uint32_t last_time;
    double x, y;
} swipe;

#define REAL(symbol) ((__typeof__(&symbol))dlsym(RTLD_NEXT, #symbol))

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
    if (swipe.device_destroy.notify)
        wl_list_remove(&swipe.device_destroy.link);
    memset(&swipe, 0, sizeof(swipe));
}

static void cancel_swipe(uint32_t time)
{
    if (swipe.route == FOUR_FINGER) {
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

static void send_update(struct wlr_pointer_swipe_update_event event)
{
    swipe.x += event.dx;
    swipe.y += event.dy;
    if (swipe.axis == UNDECIDED) {
        if (fmax(fabs(swipe.x), fabs(swipe.y)) < 12.0)
            return;
        swipe.axis = fabs(swipe.x) > fabs(swipe.y) ? HORIZONTAL : VERTICAL;
        event.dy = swipe.y;
    }
    if (swipe.axis == HORIZONTAL)
        return;

    // Umbriel's native swipe uses the Y axis for vertical workspaces.
    event.fingers = 3;
    event.dx = 0;
    emit(&cursor->events.swipe_update, &event);
}

static void finish_swipe(struct wlr_pointer_swipe_end_event *event)
{
    if (swipe.route == FOUR_FINGER) {
        emit(&cursor->events.swipe_end, event);
        if (!locked && !event->cancelled && swipe.axis == HORIZONTAL && fabs(swipe.x) >= 35.0)
            ipc_action(event_loop, swipe.x < 0 ? "window-focus-left" : "window-focus-right");
    }
    clear_swipe();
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
    swipe.route = FOUR_FINGER;
    swipe.begin.fingers = 3;
    emit(&cursor->events.swipe_begin, &swipe.begin);
}

void wl_signal_emit_mutable(struct wl_signal *signal, void *data)
{
    if (cursor && signal == &cursor->events.swipe_begin) {
        begin_swipe(data);
    } else if (cursor && swipe.route != IDLE && signal == &cursor->events.swipe_update) {
        struct wlr_pointer_swipe_update_event *event = data;
        swipe.last_time = event->time_msec;
        if (swipe.route == FOUR_FINGER)
            send_update(*event);
    } else if (cursor && swipe.route != IDLE && signal == &cursor->events.swipe_end) {
        finish_swipe(data);
    } else {
        emit(signal, data);
    }
}
