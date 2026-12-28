#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <wayland-client.h>
#include "ext-foreign-toplevel-list-v1.h"
#include "cosmic-toplevel-info-unstable-v1.h"
static struct ext_foreign_toplevel_list_v1 *list;
static struct zcosmic_toplevel_info_v1 *info;
struct window {struct ext_foreign_toplevel_handle_v1 *h; struct zcosmic_toplevel_handle_v1 *c; char *app; int active;};
static int event(const void*,void*,uint32_t,const struct wl_message*,union wl_argument*);
static void watch(void *o,void *w){if(!o||wl_proxy_add_dispatcher(o,event,w,NULL))exit(1);}
static int event(const void *ctx,void *t,uint32_t op,const struct wl_message *m,union wl_argument *a){
 struct window *w=(void*)ctx;
 if(t==list && !strcmp(m->name,"toplevel")){
  w=calloc(1,sizeof *w);if(!w)exit(1);
  w->h=(void*)a[0].o;watch(w->h,w);
  w->c=zcosmic_toplevel_info_v1_get_cosmic_toplevel(info,w->h);watch(w->c,w);
 }else if(w){
  if(!strcmp(m->name,"closed")){
   printf("%p 0 -\n",(void*)w);
   zcosmic_toplevel_handle_v1_destroy(w->c);ext_foreign_toplevel_handle_v1_destroy(w->h);free(w->app);free(w);return 0;
  }else if(!strcmp(m->name,"app_id")){
   free(w->app);w->app=strdup(a[0].s);if(!w->app)exit(1);
   w->app[strcspn(w->app,"\r\n")]=0;
  }else if(!strcmp(m->name,"state")){
   uint32_t *s;w->active=0;wl_array_for_each(s,a[0].a)if(*s==2)w->active=1;
  }else return 0;
  if(w->app&&*w->app)printf("%p %d %s\n",(void*)w,w->active+1,w->app);
 }
 return 0;
}
static void reg(void*d,struct wl_registry*r,uint32_t id,const char*n,uint32_t v){
 if(!strcmp(n,"zcosmic_toplevel_info_v1")&&v>=3)info=wl_registry_bind(r,id,&zcosmic_toplevel_info_v1_interface,3);
 if(!strcmp(n,"ext_foreign_toplevel_list_v1"))list=wl_registry_bind(r,id,&ext_foreign_toplevel_list_v1_interface,1);
}
static void removed(void*d,struct wl_registry*r,uint32_t id){}
int main(void){
 setvbuf(stdout,NULL,_IOLBF,0);
 struct wl_display*d=wl_display_connect(NULL);if(!d)return 1;
 struct wl_registry*r=wl_display_get_registry(d);
 const struct wl_registry_listener l={reg,removed};
 wl_registry_add_listener(r,&l,NULL);
 if(wl_display_roundtrip(d)<0||!info||!list)return 1;
 watch(list,NULL);watch(info,NULL);
 while(wl_display_dispatch(d)>=0){}
 return 1;
}
