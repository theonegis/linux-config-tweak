// Track only Wayland handles in memory, without storing titles or keyboard input.
#include <wayland-client.h>
#include <poll.h>
#include <signal.h>
#include <sys/signalfd.h>
#include <unistd.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "ext-foreign-toplevel-list-v1.h"
#include "cosmic-toplevel-info-unstable-v1.h"
#include "cosmic-toplevel-management-unstable-v1.h"

static struct ext_foreign_toplevel_list_v1 *list;
static struct zcosmic_toplevel_info_v1 *info;
static struct zcosmic_toplevel_manager_v1 *manager;
static struct wl_seat *seat;
struct window {
    struct wl_list link;
    struct ext_foreign_toplevel_handle_v1 *handle;
    struct zcosmic_toplevel_handle_v1 *cosmic;
};
static struct wl_list windows;
static int can_activate;
static struct window *focused;

// Keep a stable ring. Reordering the list on activation would bounce
// between the two most recently used windows on every request.
static struct window *cycle_window(int reverse) {
    if (wl_list_empty(&windows)) return NULL;
    struct wl_list *start = focused ? &focused->link : &windows;
    struct wl_list *link = reverse ? start->prev : start->next;
    if (link == &windows) link = reverse ? windows.prev : windows.next;
    struct window *next = wl_container_of(link, next, link);
    return next == focused ? NULL : next;
}

static int check_cycle(void) {
    struct window w[4] = {0};
    if (cycle_window(0)) return 1;
    for (int i=0;i<4;i++) wl_list_insert(windows.prev, &w[i].link);
    focused = &w[1];
    for (int i=2;i<11;i++) {
        focused=cycle_window(0);
        if (focused!=&w[i%4]) return 1;
    }
    for (int i=9;i>=2;i--) {
        focused=cycle_window(1);
        if (focused!=&w[i%4]) return 1;
    }
    wl_list_remove(&w[3].link);
    if (cycle_window(0)!=&w[0] || cycle_window(1)!=&w[1]) return 1;
    wl_list_remove(&w[0].link);
    wl_list_remove(&w[1].link);
    if (cycle_window(0)) return 1;
    puts("Window cycle OK: forward/reverse wrap, close, single, empty");
    return 0;
}
static void watch(void *, void *);

static int event(const void *ctx, void *target, uint32_t op,
                 const struct wl_message *msg, union wl_argument *args) {
    struct window *w=(void *)ctx;
    if (target==list && !strcmp(msg->name,"toplevel")) {
        w=calloc(1,sizeof(*w));
        if (!w) exit(1);
        wl_list_insert(windows.prev,&w->link);
        w->handle=(void *)args[0].o;
        watch(w->handle,w);
        w->cosmic=zcosmic_toplevel_info_v1_get_cosmic_toplevel(info,w->handle);
        watch(w->cosmic,w);
    } else if (target==manager && !strcmp(msg->name,"capabilities")) {
        uint32_t *value;
        can_activate=0;
        wl_array_for_each(value,args[0].a)
            if (*value==ZCOSMIC_TOPLEVEL_MANAGER_V1_ZCOSMIC_TOPLELEVEL_MANAGEMENT_CAPABILITIES_V1_ACTIVATE) can_activate=1;
    } else if (w && !strcmp(msg->name,"closed")) {
        if (focused == w) focused = NULL;
        wl_list_remove(&w->link);
        zcosmic_toplevel_handle_v1_destroy(w->cosmic);
        ext_foreign_toplevel_handle_v1_destroy(w->handle);
        free(w);
    } else if (w && !strcmp(msg->name,"state")) {
        uint32_t *value;
        wl_array_for_each(value,args[0].a)
            if (*value==ZCOSMIC_TOPLEVEL_HANDLE_V1_STATE_ACTIVATED) focused = w;
    }
    return 0;
}
static void watch(void *obj,void *ctx) {
    if (!obj || wl_proxy_add_dispatcher(obj,event,ctx,NULL)) exit(1);
}
static void add(void *data,struct wl_registry *r,uint32_t id,const char *name,uint32_t v) {
    if (!strcmp(name,"zcosmic_toplevel_info_v1") && v>=3)
        info=wl_registry_bind(r,id,&zcosmic_toplevel_info_v1_interface,3);
    if (!strcmp(name,"ext_foreign_toplevel_list_v1"))
        list=wl_registry_bind(r,id,&ext_foreign_toplevel_list_v1_interface,1);
    if (!strcmp(name,"zcosmic_toplevel_manager_v1"))
        manager=wl_registry_bind(r,id,&zcosmic_toplevel_manager_v1_interface,1);
    if (!seat && !strcmp(name,"wl_seat")) seat=wl_registry_bind(r,id,&wl_seat_interface,1);
}
static void removed(void *data,struct wl_registry *r,uint32_t id) {}
int main(int argc,char **argv) {
    sigset_t mask;
    sigemptyset(&mask);
    sigaddset(&mask,SIGUSR1);
    sigaddset(&mask,SIGUSR2);
    sigaddset(&mask,SIGRTMIN+1);
    if (sigprocmask(SIG_BLOCK,&mask,NULL)<0) return 1;
    int fd=signalfd(-1,&mask,SFD_CLOEXEC);
    wl_list_init(&windows);
    if (argc==2 && !strcmp(argv[1],"--self-test")) return check_cycle();
    struct wl_display *d=wl_display_connect(NULL);
    if (!d || fd<0) return 1;
    const struct wl_registry_listener listener={add,removed};
    wl_registry_add_listener(wl_display_get_registry(d),&listener,NULL);
    if (wl_display_roundtrip(d)<0 || !info || !manager || !list || !seat) return 1;
    watch(info,NULL); watch(manager,NULL); watch(list,NULL); watch(seat,NULL);
    for (int i=0;i<3;i++) if (wl_display_roundtrip(d)<0) return 1;
    if (!can_activate) {fprintf(stderr,"COSMIC activation unavailable\n");return 2;}
    if (argc==2 && !strcmp(argv[1],"--check")) {
        printf("COSMIC activation available, handles: %d\n",wl_list_length(&windows));
        return 0;
    }
    struct pollfd fds[]={{wl_display_get_fd(d),POLLIN,0},{fd,POLLIN,0}};
    while (wl_display_flush(d)>=0 && poll(fds,2,-1)>0) {
        if (fds[0].revents && wl_display_dispatch(d)<0) break;
        if (fds[1].revents) {
            struct signalfd_siginfo sig;
            if (read(fd,&sig,sizeof(sig))!=sizeof(sig)) break;
            if (wl_display_roundtrip(d)<0) break;
            struct window *w=cycle_window(sig.ssi_signo==(unsigned)(SIGRTMIN+1));
            if (!w) continue;
            if (sig.ssi_signo==SIGUSR2)
                fprintf(stderr,"Next window available (dry run)\n");
            else if (can_activate) {
                focused = w;
                zcosmic_toplevel_manager_v1_activate(manager,w->cosmic,seat);
            }
        }
    }
    return 1;
}
