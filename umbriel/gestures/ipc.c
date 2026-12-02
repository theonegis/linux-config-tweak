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
    struct json_tokener *parser;
    size_t bytes;
    ipc_reply callback;
    void *data;
};

void ipc_cancel(struct ipc_request *request)
{
    if (!request)
        return;
    if (request->reader)
        wl_event_source_remove(request->reader);
    if (request->timer)
        wl_event_source_remove(request->timer);
    if (request->parser)
        json_tokener_free(request->parser);
    close(request->fd);
    free(request);
}

static int complete(struct ipc_request *request, struct json_object *reply)
{
    ipc_reply callback = request->callback;
    void *data = request->data;
    ipc_cancel(request);
    if (callback)
        callback(reply, data);
    json_object_put(reply);
    return 0;
}

static int timeout(void *data)
{
    return complete(data, NULL);
}

static int receive(int fd, uint32_t mask, void *data)
{
    struct ipc_request *request = data;
    if (mask & WL_EVENT_READABLE) {
        char buffer[8192];
        ssize_t size = recv(fd, buffer, sizeof(buffer), 0);
        if (size <= 0 || (request->bytes += (size_t)size) > 1024 * 1024)
            return complete(request, NULL);
        struct json_object *reply = json_tokener_parse_ex(request->parser, buffer, (int)size);
        enum json_tokener_error error = json_tokener_get_error(request->parser);
        if (error != json_tokener_continue)
            return complete(request, reply);
        // A peer may close after writing several chunks. Drain the remainder
        // on subsequent readable events before handling the hangup.
        return 0;
    }
    return complete(request, NULL);
}

struct ipc_request *ipc_send(struct wl_event_loop *loop, const char *message, ipc_reply callback, void *data)
{
    const char *path = getenv("UMBRIEL_SOCKET");
    struct sockaddr_un address = {.sun_family = AF_UNIX};
    char line[512];
    int length = snprintf(line, sizeof(line), "%s\n", message);
    if (!loop || !path || strlen(path) >= sizeof(address.sun_path) || length < 0 || (size_t)length >= sizeof(line))
        return NULL;
    strcpy(address.sun_path, path);

    struct ipc_request *request = calloc(1, sizeof(*request));
    if (!request)
        return NULL;
    request->fd = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (request->fd < 0 || connect(request->fd, (void *)&address, sizeof(address)) < 0 ||
        send(request->fd, line, (size_t)length, MSG_NOSIGNAL) != length) {
        ipc_cancel(request);
        return NULL;
    }
    request->callback = callback;
    request->data = data;
    request->parser = json_tokener_new();
    request->reader = wl_event_loop_add_fd(loop, request->fd, WL_EVENT_READABLE, receive, request);
    request->timer = wl_event_loop_add_timer(loop, timeout, request);
    if (!request->parser || !request->reader || !request->timer || wl_event_source_timer_update(request->timer, 150) < 0) {
        ipc_cancel(request);
        return NULL;
    }
    return request;
}
