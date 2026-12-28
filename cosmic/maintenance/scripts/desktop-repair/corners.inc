#include <sys/mman.h>
#include <stdio.h>
/* All geometry is per toplevel in surface-local units. Never infer state from size. */
#define EDGE 9
struct warp_view {
 struct wl_surface *parent, *tile[4];
 struct wl_subsurface *sub[4];
 uint32_t xdg, top;
 int width,height,lastw,lasth;
 bool square;
 struct warp_view *next;
};
struct warp_ctx {
 struct wl_compositor *comp;
 struct wl_subcompositor *sc;
 struct wl_shm *shm;
 struct wl_buffer *buf;
 struct warp_view *head;
};
static bool use_corners,verbose;
__attribute__((constructor)) static void warp_init(void){
 char path[4096]={0};
 if(readlink("/proc/self/exe",path,sizeof path-1)<0)return;
 use_corners=!strcmp(path,"/opt/warpdotdev/warp-terminal/warp");
 verbose=use_corners&&getenv("WARP_CORNER_TRACE");
 if(use_corners && getenv("WARP_CORNERS_SAVED_PRELOAD")){
  char *old=getenv("WARP_CORNERS_SAVED_PRELOAD");
  if(*old)setenv("LD_PRELOAD",old,1);else unsetenv("LD_PRELOAD");
  unsetenv("WARP_CORNERS_SAVED_PRELOAD");
 }
 if(verbose)fprintf(stderr,"CornerState native client ready\n");
}
static void warp_hide(struct warp_view *v){
 for(int i=0;i<4;i++){
  if(v->sub[i]) wl_subsurface_destroy(v->sub[i]);
  if(v->tile[i]) wl_surface_destroy(v->tile[i]);
  v->sub[i]=NULL;v->tile[i]=NULL;
 }
 v->lastw=v->lasth=0;
}
static struct wl_buffer *warp_pixel(struct warp_ctx *c){
 int fd=memfd_create("warp-border",MFD_CLOEXEC);
 if(fd<0)return NULL;
 uint32_t px[EDGE*EDGE];
 for(int i=0;i<EDGE*EDGE;i++)px[i]=0xff183f48;
 if(write(fd,px,sizeof px)!=sizeof px){close(fd);return NULL;}
 struct wl_shm_pool *pool=wl_shm_create_pool(c->shm,fd,sizeof px);
 close(fd);if(!pool)return NULL;
 struct wl_buffer *b=wl_shm_pool_create_buffer(pool,0,EDGE,EDGE,EDGE*4,WL_SHM_FORMAT_ARGB8888);
 wl_shm_pool_destroy(pool);return b;
}
static void warp_apply(struct warp_ctx *c,struct warp_view *v){
 if(!v->square){warp_hide(v);return;}
 if(!c->comp||!c->sc||!c->shm||v->width<2*EDGE||v->height<2*EDGE)return;
 if(v->width==v->lastw&&v->height==v->lasth)return;
 if(!c->buf)c->buf=warp_pixel(c);
 if(!c->buf)return;
 for(int i=0;i<4;i++){
  if(!v->tile[i]){
   struct wl_surface *tile=v->tile[i]=wl_compositor_create_surface(c->comp);
   if(!tile){warp_hide(v);return;}
   v->sub[i]=wl_subcompositor_get_subsurface(c->sc,tile,v->parent);
   if(!v->sub[i]){warp_hide(v);return;}
   wl_subsurface_place_below(v->sub[i],v->parent);
   struct wl_region *empty=wl_compositor_create_region(c->comp);
   if(!empty){warp_hide(v);return;}
   wl_surface_set_input_region(tile,empty);
   wl_region_destroy(empty);
   wl_surface_attach(tile,c->buf,0,0);
   wl_surface_damage(tile,0,0,EDGE,EDGE);
   wl_surface_commit(tile);
  }
  wl_subsurface_set_position(v->sub[i],i&1?v->width-EDGE:0,i&2?v->height-EDGE:0);
 }
 v->lastw=v->width;v->lasth=v->height;
}
static void warp_new(struct wl_proxy *p,struct wl_proxy *n,union wl_argument *a){
 if(!use_corners)return;
 const char *type=n->object.interface->name;
 struct warp_ctx *c=p->display->warp;
 if(!strcmp(type,"xdg_surface")&&c){
  struct warp_view *v=calloc(1,sizeof *v);if(!v)return;
  v->xdg=n->object.id;v->parent=(struct wl_surface*)a[1].o;v->next=c->head;c->head=v;
 }else if(!strcmp(type,"xdg_toplevel")&&c){
  for(struct warp_view *v=c->head;v;v=v->next)if(v->xdg==p->object.id)v->top=n->object.id;
 }
}
static void warp_before(struct wl_proxy *p,uint32_t op){
 if(!use_corners||op!=0||strcmp(p->object.interface->name,"xdg_surface"))return;
 struct warp_ctx *c=p->display->warp;if(!c)return;
 for(struct warp_view **q=&c->head;*q;q=&(*q)->next)if((*q)->xdg==p->object.id){
  struct warp_view *v=*q;*q=v->next;warp_hide(v);free(v);break;
 }
}
static void warp_event(struct wl_proxy *p,struct wl_closure *e){
 if(!use_corners)return;
 struct warp_ctx *c=p->display->warp;
 const char *type=p->object.interface->name;
 union wl_argument *a=e->args;
 if(!strcmp(type,"wl_registry")&&!e->opcode){
  if(!c)c=p->display->warp=calloc(1,sizeof *c);
  if(!c)return;
  struct wl_registry *r=(struct wl_registry*)p;
#define GET(field,iface) if(!c->field&&!strcmp(a[1].s,#iface))c->field=wl_registry_bind(r,a[0].u,&iface##_interface,1)
  GET(comp,wl_compositor);GET(sc,wl_subcompositor);GET(shm,wl_shm);
#undef GET
 }else if(c&&!strcmp(e->message->name,"configure")){
  for(struct warp_view *v=c->head;v;v=v->next){
   if(v->top==p->object.id){
    uint32_t *s;bool max=false,full=false;
    wl_array_for_each(s,a[2].a){if(*s==1)max=true;if(*s==2)full=true;}
    v->square=max||full;v->width=a[0].i;v->height=a[1].i;
    if(verbose)fprintf(stderr,"CornerState id=%u max=%d fullscreen=%d w=%d h=%d\n",p->object.id,max,full,v->width,v->height);
   }else if(v->xdg==p->object.id&&v->top)warp_apply(c,v);
  }
 }
}
static void warp_end(struct wl_display *d){
 struct warp_ctx *c=d->warp;if(!c)return;
 while(c->head){struct warp_view *v=c->head;c->head=v->next;free(v);}
 free(c);d->warp=NULL;
}
