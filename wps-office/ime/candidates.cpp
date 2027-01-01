// WPS bundles a private Qt Fcitx 4 client. Leave the stock UI in charge of
// every other context. No Wayland or compositor-specific API is required.
#include <fcitx/addonfactory.h>
#include <fcitx-utils/event.h>
#include <fcitx/addonmanager.h>
#include <fcitx/candidatelist.h>
#include <fcitx/inputcontext.h>
#include <fcitx/inputpanel.h>
#include <fcitx/instance.h>
#include <fcitx/userinterfacemanager.h>
#include <cairo-xcb.h>
#include <pango/pangocairo.h>
#include <xcb/xinerama.h>
#include <algorithm>
#include <cmath>
#include <memory>
#include <string>
#include <vector>

namespace {
using namespace fcitx;
using Watch = std::unique_ptr<HandlerTableEntry<EventHandler>>;
template<class T> auto own(T *p) { return std::unique_ptr<T,decltype(&free)>(p,free); }
constexpr int Previous = -2, Next = -3;
struct Tile {
    std::string label;
    int x, y, w, id;
};
struct Screen { int x,y,w,h; };

void color(cairo_t *cr, int rgb) {
    cairo_set_source_rgb(cr,(rgb>>16)/255.,((rgb>>8)&255)/255.,(rgb&255)/255.);
}
void rounded(cairo_t *cr,int x,int y,int w,int h,int r) {
    cairo_new_sub_path(cr);
    cairo_arc(cr,x+w-r,y+r,r,-M_PI/2,0);
    cairo_arc(cr,x+w-r,y+h-r,r,0,M_PI/2);
    cairo_arc(cr,x+r,y+h-r,r,M_PI/2,M_PI);
    cairo_arc(cr,x+r,y+r,r,M_PI,3*M_PI/2);
    cairo_close_path(cr);
}
bool target(InputContext *ic) {
    const auto &p=ic->program();
    return ic->frontendName()=="fcitx4" && ic->display().starts_with("x11:") &&
        (p=="wps" || p=="et" || p=="wpp" || p=="wpspdf" || p=="wpsoffice");
}
// A marker callback tells Fcitx that the panel has already been drawn.
// It holds no reference to this module or the input context.
void drawn(InputContext *) {}

class Candidates final : public AddonInstance {
    Instance *instance;
    std::vector<Watch> watches;
    std::unique_ptr<EventSourceIO> io;
    TrackableObjectReference<InputContext> source;
    std::weak_ptr<CandidateList> displayed;
    xcb_connection_t *conn=nullptr;
    xcb_window_t window=0;
    xcb_visualtype_t *visual=nullptr;
    xcb_screen_t *screen=nullptr;
    std::vector<Tile> tiles;
    int width=0,height=0,hover=-1,active=-1,caret=-1;
    static constexpr int line=64, margin=16;
    bool connect() {
        if (conn) return window && !xcb_connection_has_error(conn);
        conn=xcb_connect(nullptr,nullptr);
        if (!conn || xcb_connection_has_error(conn)) return false;
        screen=xcb_setup_roots_iterator(xcb_get_setup(conn)).data;
        auto request=xcb_get_property(conn,0,screen->root,XCB_ATOM_RESOURCE_MANAGER,
                                      XCB_ATOM_STRING,0,65536);
        if (auto data=own(xcb_get_property_reply(conn,request,nullptr))) {
            std::string options(static_cast<char*>(xcb_get_property_value(data.get())),
                                xcb_get_property_value_length(data.get()));
            auto pos=options.find("Xft.dpi:");
            if (pos!=std::string::npos && strtod(options.c_str()+pos+8,nullptr)>96) return false;
        }
        for (auto d=xcb_screen_allowed_depths_iterator(screen); d.rem; xcb_depth_next(&d)) {
            if (d.data->depth!=32) continue;
            for(auto v=xcb_depth_visuals_iterator(d.data); v.rem; xcb_visualtype_next(&v)) {
                if (v.data->_class==XCB_VISUAL_CLASS_TRUE_COLOR) { visual=v.data; break; }
            }
        }
        if(!visual) return false;
        auto cmap=xcb_generate_id(conn);
        xcb_create_colormap(conn,XCB_COLORMAP_ALLOC_NONE,cmap,screen->root,visual->visual_id);
        auto id=xcb_generate_id(conn);
        const uint32_t values[]={0,0,1,XCB_EVENT_MASK_EXPOSURE|XCB_EVENT_MASK_BUTTON_PRESS|
            XCB_EVENT_MASK_POINTER_MOTION|XCB_EVENT_MASK_LEAVE_WINDOW,cmap};
        auto create=xcb_create_window_checked(conn,32,id,screen->root,0,0,1,1,0,
            XCB_WINDOW_CLASS_INPUT_OUTPUT,visual->visual_id,XCB_CW_BACK_PIXEL|
            XCB_CW_BORDER_PIXEL|XCB_CW_OVERRIDE_REDIRECT|XCB_CW_EVENT_MASK|XCB_CW_COLORMAP,values);
        if(own(xcb_request_check(conn,create))) return false;
        static constexpr char name[]="WowType WPS";
        xcb_change_property(conn,XCB_PROP_MODE_REPLACE,id,XCB_ATOM_WM_NAME,XCB_ATOM_STRING,
                            8,sizeof(name)-1,name);
        io=instance->eventLoop().addIOEvent(xcb_get_file_descriptor(conn),IOEventFlag::In,
            [this](EventSourceIO*,int,IOEventFlags) {
                while(auto event=own(xcb_poll_for_event(conn))) handle(event.get());
                return !xcb_connection_has_error(conn);
            });
        if(io) window=id;
        return bool(io);
    }
    Screen monitor(const Rect &caret) {
        if(auto reply=own(xcb_xinerama_query_screens_reply(conn,
                           xcb_xinerama_query_screens(conn),nullptr))) {
            for (auto s=xcb_xinerama_query_screens_screen_info_iterator(reply.get());
                 s.rem;xcb_xinerama_screen_info_next(&s)) {
                const auto &r=*s.data;
                if(caret.left()>=r.x_org && caret.left()<r.x_org+r.width &&
                   caret.top()>=r.y_org && caret.top()<r.y_org+r.height)
                    return {r.x_org,r.y_org,r.width,r.height};
            }
        }
        return {0,0,screen->width_in_pixels,screen->height_in_pixels};
    }
    void hide() {
        if(source.isNull()) return;
        source.unwatch();
        displayed.reset();
        tiles.clear();
        xcb_unmap_window(conn,window);
        xcb_flush(conn);
    }
    void handle(xcb_generic_event_t *e) {
        auto *ic=source.get();
        if(!ic || !ic->hasFocus()) return;
        const auto type=e->response_type&127;
        if(type==XCB_EXPOSE) { paint(); return; }
        int id=-1;
        if(type!=XCB_LEAVE_NOTIFY){
            if(type!=XCB_MOTION_NOTIFY && type!=XCB_BUTTON_PRESS) return;
            auto &m=*reinterpret_cast<xcb_button_press_event_t*>(e);
            for(const auto &t:tiles)
                if(m.event_x>=t.x && m.event_x<t.x+t.w &&
                   m.event_y>=t.y && m.event_y<t.y+line) id=t.id;
            if(type==XCB_BUTTON_PRESS){
                auto list=displayed.lock();
                if(!list || list!=ic->inputPanel().candidateList()) return;
                if(m.detail==4) id=Previous;
                else if(m.detail==5) id=Next;
                else if(m.detail!=1) return;
                if(id>=0 && id<list->size()) {
                    list->candidate(id).select(ic);
                } else if(auto *p=list->toPageable()) {
                    if(id==Previous && p->hasPrev()) p->prev();
                    else if(id==Next && p->hasNext()) p->next();
                    else return;
                    ic->updateUserInterface(UserInterfaceComponent::InputPanel);
                }
                return;
            }
        }
        if(id!=hover){hover=id;paint();}
    }
    static PangoLayout *layout(cairo_t *cr) {
        PangoLayout *p=pango_cairo_create_layout(cr);
        auto *font=pango_font_description_from_string("Sans 26");
        pango_layout_set_font_description(p,font);
        pango_font_description_free(font);
        pango_cairo_context_set_resolution(pango_layout_get_context(p),96);
        pango_layout_set_ellipsize(p,PANGO_ELLIPSIZE_END);
        return p;
    }
    void paint(){
        auto *s=cairo_xcb_surface_create(conn,window,visual,width,height);
        auto *cr=cairo_create(s);
        cairo_set_operator(cr,CAIRO_OPERATOR_CLEAR);
        cairo_paint(cr);
        cairo_set_operator(cr,CAIRO_OPERATOR_OVER);
        rounded(cr,1,1,width-2,height-2,12);
        color(cr,0xffffff);
        cairo_fill_preserve(cr);
        color(cr,0xdce3df);
        cairo_set_line_width(cr,2);
        cairo_stroke(cr);
        auto *p=layout(cr);
        for(const auto &t:tiles) {
            bool highlighted=t.id>=0 && (hover>=0?hover:active)==t.id;
            if(highlighted) {
                rounded(cr,t.x,t.y,t.w,line,12);
                color(cr,0x0eaf76);
                cairo_fill(cr);
            }
            pango_layout_set_width(p,std::max(1,t.w-16)*PANGO_SCALE);
            pango_layout_set_text(p,t.label.c_str(),-1);
            int w,h;
            pango_layout_get_pixel_size(p,&w,&h);
            color(cr,highlighted?0xffffff:t.id < -1?0x0eaf76:0x1d2321);
            cairo_move_to(cr,t.x+(t.w-w)/2,t.y+(line-h)/2);
            pango_cairo_show_layout(cr,p);
            if(t.id==-1 && caret>=0 && size_t(caret)<=t.label.size()){
                PangoRectangle pos;
                pango_layout_get_cursor_pos(p,caret,&pos,nullptr);
                int left=t.x+(t.w-w)/2, baseline=t.y+(line+h)/2;
                cairo_rectangle(cr,left,baseline-2,w,2);
                cairo_rectangle(cr,left+pos.x/PANGO_SCALE,baseline-h,2,h);
                cairo_fill(cr);
            }
        }
        g_object_unref(p);
        cairo_destroy(cr);
        cairo_surface_destroy(s);
        xcb_flush(conn);
    }
    bool show(InputContext *ic){
        auto &panel=ic->inputPanel();
        auto list=panel.candidateList();
        if(!ic->hasFocus() || !target(ic) || instance->inputMethod(ic)!="wowtype" ||
           instance->userInterfaceManager().currentUI()!="classicui" ||
           (list && list->size()>32) || !connect()) return false;
        const auto &cursor=ic->cursorRect();
        auto bounds=monitor(cursor);
        if(bounds.w<200 || bounds.h<180) return false;
        tiles.clear();
        auto *s=cairo_image_surface_create(CAIRO_FORMAT_ARGB32,1,1);
        auto *cr=cairo_create(s);
        auto *p=layout(cr);
        int x=margin,y=12;
        width=1;
        auto add=[&](std::string label,int id){
            pango_layout_set_text(p,label.c_str(),-1);
            int w;
            pango_layout_get_pixel_size(p,&w,nullptr);
            w=std::min(w+28,bounds.w-2*margin);
            if(x>margin && x+w+margin>bounds.w){y+=line;x=margin;}
            tiles.push_back({std::move(label),x,y,w,id});
            x+=w;
            width=std::max(width,x+margin);
        };
        auto text=[&](const Text &value){return instance->outputFilter(ic,value).toString();};
        auto prefix=text(panel.auxUp());
        auto preedit=prefix+text(panel.preedit())+text(panel.auxDown());
        caret=panel.preedit().cursor();
        if(caret>=0) caret+=int(prefix.size());
        if(!preedit.empty()){
            add(preedit,-1);
            x=margin;
            y+=line;
        }
        for(int i=0;list && i<list->size();i++){
            const auto &word=list->candidate(i);
            if(word.isPlaceHolder()) continue;
            auto label=text(word.hasCustomLabel()?word.customLabel():list->label(i));
            add(label+text(word.textWithComment()),i);
            if(list->layoutHint()==CandidateLayoutHint::Vertical){x=margin;y+=line;}
        }
        if(auto *page=list?list->toPageable():nullptr){
            if(page->hasPrev()) add("‹",Previous);
            if(page->hasNext()) add("›",Next);
        }
        g_object_unref(p);
        cairo_destroy(cr);
        cairo_surface_destroy(s);
        height=tiles.empty()?0:tiles.back().y+line+12;
        if(tiles.empty() || height>bounds.h) return false;
        source=ic->watch();
        displayed=list;
        hover=-1;
        active=list?list->cursorIndex():-1;
        int left=std::clamp(cursor.left(),bounds.x,bounds.x+bounds.w-width);
        int top=cursor.bottom()+2;
        if(top+height>bounds.y+bounds.h) top=cursor.top()-height-2;
        top=std::clamp(top,bounds.y,bounds.y+bounds.h-height);
        const uint32_t values[]={uint32_t(left),uint32_t(top),uint32_t(width),
                                 uint32_t(height),XCB_STACK_MODE_ABOVE};
        xcb_configure_window(conn,window,XCB_CONFIG_WINDOW_X|XCB_CONFIG_WINDOW_Y|
            XCB_CONFIG_WINDOW_WIDTH|XCB_CONFIG_WINDOW_HEIGHT|XCB_CONFIG_WINDOW_STACK_MODE,values);
        xcb_map_window(conn,window);
        paint();
        return true;
    }
public:
    explicit Candidates(Instance *i):instance(i){
        auto observe=[this](EventType type,EventHandler handler){
            watches.emplace_back(instance->watchEvent(type,EventWatcherPhase::PostInputMethod,handler));
        };
        observe(EventType::InputContextFlushUI,[this](Event &e){
            auto &ev=static_cast<InputContextFlushUIEvent&>(e);
            if(ev.component()!=UserInterfaceComponent::InputPanel) return;
            auto *ic=ev.inputContext();
            auto &panel=ic->inputPanel();
            const auto &callback=panel.customInputPanelCallback();
            auto *fn=callback.target<void(*)(InputContext*)>();
            if(fn && *fn==drawn) panel.setCustomInputPanelCallback({});
            if(!callback && !panel.customVirtualKeyboardCallback() && show(ic)){
                panel.setCustomInputPanelCallback(drawn);
            } else if(ic==source.get()) hide();
        });
        for(auto type:{EventType::InputContextDestroyed,EventType::InputContextFocusOut,
                       EventType::InputContextFocusIn}){
            observe(type,[this,type](Event &e){
                auto *ic=static_cast<InputContextEvent&>(e).inputContext();
                bool entering=type==EventType::InputContextFocusIn;
                if(entering ? ic!=source.get() : ic==source.get()) hide();
            });
        }
        observe(EventType::InputContextCursorRectChanged,[this](Event &e){
            auto *ic=static_cast<InputContextEvent&>(e).inputContext();
            if(ic==source.get() && !show(ic)) hide();
        });
    }
    ~Candidates() override {
        io.reset();
        if(conn) xcb_disconnect(conn);
    }
};
class Factory final: public AddonFactory {
    AddonInstance *create(AddonManager *m) override { return new Candidates(m->instance()); }
};
}
FCITX_ADDON_FACTORY_V2(wpscandidate,Factory);
