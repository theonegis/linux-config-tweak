#include "ipc.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

struct ipc_request {
    int fd;
    struct wl_event_source *reader, *timer;
};

static int complete(void *data)
{
    struct ipc_request *request = data;
    if (request->reader)
        wl_event_source_remove(request->reader);
    if (request->timer)
        wl_event_source_remove(request->timer);
    if (request->fd >= 0)
        close(request->fd);
    free(request);
    return 0;
}

static int receive(int fd, uint32_t mask, void *data)
{
    // Keep the connection open until the compositor has processed the action.
    if (mask & WL_EVENT_READABLE) {
        char reply[256];
        recv(fd, reply, sizeof(reply), 0);
    }
    return complete(data);
}

void ipc_action(struct wl_event_loop *loop, const char *action)
{
    const char *path = getenv("UMBRIEL_SOCKET");
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    char line[128];
    int length = snprintf(line, sizeof(line), "{\"cmd\":\"action\",\"action\":\"%s\"}\n", action);
    if (!loop || !path || strlen(path) >= sizeof(address.sun_path) || length < 0 || (size_t)length >= sizeof(line))
        return;
    strcpy(address.sun_path, path);

    struct ipc_request *request = calloc(1, sizeof(*request));
    if (!request)
        return;
    request->fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (request->fd < 0 || connect(request->fd, (void *)&address, sizeof(address)) < 0 ||
        send(request->fd, line, (size_t)length, MSG_NOSIGNAL) != length) {
        complete(request);
        return;
    }
    request->reader = wl_event_loop_add_fd(loop, request->fd, WL_EVENT_READABLE, receive, request);
    request->timer = wl_event_loop_add_timer(loop, complete, request);
    if (!request->reader || !request->timer || wl_event_source_timer_update(request->timer, 150) < 0)
        complete(request);
}
