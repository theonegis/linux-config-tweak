#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>
#include <wayland-server-core.h>
#include <wlr/types/wlr_cursor.h>
#include <wlr/types/wlr_pointer.h>
#include <wlr/types/wlr_session_lock_v1.h>

static const char *layout = "scrolling";
static unsigned fingers, begins, ends, launcher_opens, launcher_closes, minimizes;
static double total_x, total_y;
static bool ended_cancelled;

static void on_begin(struct wl_listener *listener, void *data)
{
    (void)listener;
    fingers = ((struct wlr_pointer_swipe_begin_event *)data)->fingers;
    begins++;
}

static void on_update(struct wl_listener *listener, void *data)
{
    (void)listener;
    struct wlr_pointer_swipe_update_event *event = data;
    assert(event->fingers == fingers);
    total_x += event->dx;
    total_y += event->dy;
}

static void on_end(struct wl_listener *listener, void *data)
{
    (void)listener;
    ended_cancelled = ((struct wlr_pointer_swipe_end_event *)data)->cancelled;
    ends++;
}

static int respond(int fd, uint32_t mask, void *data)
{
    (void)mask;
    (void)data;
    int client = accept4(fd, NULL, NULL, SOCK_CLOEXEC | SOCK_NONBLOCK);
    assert(client >= 0);
    char request[384] = {0}, reply[384] = "{\"ok\":null}\n";
    assert(read(client, request, sizeof(request) - 1) > 0);
    if (strstr(request, "workspaces")) {
        snprintf(reply, sizeof(reply), "{\"ok\":[{\"focused\":true,\"layout\":\"%s\"}]}\n", layout);
    } else if (strstr(request, "\"windows\"")) {
        snprintf(reply, sizeof(reply),
                 "{\"ok\":[{\"minimizable\":true,\"minimized\":%s,\"id\":\"a\"},"
                 "{\"minimizable\":true,\"minimized\":true,\"id\":\"b\"},"
                 "{\"minimizable\":false,\"minimized\":false,\"id\":\"c\"}]}\n", minimizes ? "true" : "false");
    } else if (strstr(request, "panel-open launcher")) {
        ++launcher_opens;
    } else if (strstr(request, "panel-close launcher")) {
        ++launcher_closes;
    } else if (strstr(request, "window-minimize")) {
        assert(strstr(request, "\"a\""));
        ++minimizes;
    } else {
        assert(!"unexpected IPC request");
    }
    assert(write(client, reply, strlen(reply)) == (ssize_t)strlen(reply));
    close(client);
    return 0;
}

static void dispatch(struct wl_event_loop *loop)
{
    for (unsigned step = 0; step < 12; ++step)
        assert(wl_event_loop_dispatch(loop, step < 4 ? 5 : 0) == 0);
}

static void swipe(struct wlr_cursor *cursor, struct wl_event_loop *loop,
                  unsigned count, double x, double y, bool cancelled)
{
    struct wlr_pointer_swipe_begin_event begin = {.time_msec = 1, .fingers = count};
    struct wlr_pointer_swipe_update_event update = {.time_msec = 2, .fingers = count, .dx = x, .dy = y};
    struct wlr_pointer_swipe_end_event end = {.time_msec = 3, .cancelled = cancelled};
    begins = ends = fingers = 0;
    total_x = total_y = 0;
    wl_signal_emit_mutable(&cursor->events.swipe_begin, &begin);
    wl_signal_emit_mutable(&cursor->events.swipe_update, &update);
    wl_signal_emit_mutable(&cursor->events.swipe_end, &end);
    dispatch(loop);
}

int main(void)
{
    const char *path = getenv("UMBRIEL_SOCKET");
    assert(path);
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    assert(strlen(path) < sizeof(address.sun_path));
    strcpy(address.sun_path, path);
    int listener = socket(AF_UNIX, SOCK_STREAM | SOCK_CLOEXEC, 0);
    assert(listener >= 0 && bind(listener, (void *)&address, sizeof(address)) == 0 && listen(listener, 4) == 0);

    struct wl_display *display = wl_display_create();
    struct wl_event_loop *loop = wl_display_get_event_loop(display);
    struct wl_event_source *source = wl_event_loop_add_fd(loop, listener, WL_EVENT_READABLE, respond, NULL);
    struct wlr_cursor *cursor = wlr_cursor_create();
    struct wl_listener begin = {.notify = on_begin}, update = {.notify = on_update}, end = {.notify = on_end};
    wl_signal_add(&cursor->events.swipe_begin, &begin);
    wl_signal_add(&cursor->events.swipe_update, &update);
    wl_signal_add(&cursor->events.swipe_end, &end);

    swipe(cursor, loop, 4, -65, 1, false);
    assert(begins == 1 && ends == 1 && fingers == 3 && total_x == -65 && total_y == 1);
    swipe(cursor, loop, 4, 2, 65, false);
    assert(begins == 1 && ends == 1 && fingers == 3 && total_x == 2 && total_y == 65);
    layout = "stacking";
    swipe(cursor, loop, 4, -65, 2, false);
    assert(begins == 1 && ends == 1 && fingers == 3 && total_x == 0 && total_y == 65);
    swipe(cursor, loop, 4, 65, 2, false);
    assert(begins == 1 && ends == 1 && fingers == 3 && total_x == 0 && total_y == -65);
    swipe(cursor, loop, 4, 1, -65, false);
    assert(launcher_opens == 1 && total_x == 0 && total_y == 0);
    swipe(cursor, loop, 4, 1, 65, false);
    assert(launcher_closes == 1 && minimizes == 1);
    swipe(cursor, loop, 4, 1, 65, false);
    assert(launcher_closes == 2 && minimizes == 1);
    swipe(cursor, loop, 4, 1, -65, true);
    assert(ended_cancelled && launcher_opens == 1 && minimizes == 1);
    swipe(cursor, loop, 3, -65, 0, false);
    assert(begins == 0 && ends == 0);
    swipe(cursor, loop, 2, -65, 0, false);
    assert(begins == 1 && ends == 1 && fingers == 2 && total_x == -65);
    layout = "master";
    swipe(cursor, loop, 4, -65, 0, false);
    assert(fingers == 4);

    assert(!getenv("LD_PRELOAD"));
    layout = "stacking";
    struct wlr_session_lock_manager_v1 *manager = wlr_session_lock_manager_v1_create(display);
    assert(manager);
    struct wlr_session_lock_v1 lock = {0};
    wl_signal_init(&lock.events.unlock);
    wl_signal_init(&lock.events.destroy);
    wl_signal_emit_mutable(&manager->events.new_lock, &lock);
    swipe(cursor, loop, 4, 0, -65, false);
    assert(begins == 0 && ends == 0 && launcher_opens == 1);
    wl_signal_emit_mutable(&lock.events.unlock, &lock);
    wl_signal_emit_mutable(&lock.events.destroy, &lock);
    swipe(cursor, loop, 4, 0, -65, false);
    assert(launcher_opens == 2);

    // An unavailable IPC socket leaves Umbriel's original four-finger route.
    wl_event_source_remove(source);
    close(listener);
    unlink(path);
    swipe(cursor, loop, 4, -65, 0, false);
    assert(fingers == 4 && total_x == -65);

    wl_list_remove(&begin.link);
    wl_list_remove(&update.link);
    wl_list_remove(&end.link);

    wlr_cursor_destroy(cursor);
    wl_display_destroy(display);
    puts("Swipe routing and gesture cancellation passed.");
}
