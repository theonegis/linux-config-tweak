#include <hb.h>
#include <hb-ot.h>
#include <stdio.h>
int main(int argc,char**argv){
 hb_blob_t*blob=hb_blob_create_from_file_or_fail(argv[1]);hb_face_t*face=hb_face_create(blob,0);
 hb_font_t *font=hb_font_create(face);hb_ot_font_set_funcs(font);
 for(int i=2;i<argc;i++){
 hb_buffer_t*buf=hb_buffer_create();hb_buffer_add_utf8(buf,argv[i],-1,0,-1);
 hb_buffer_guess_segment_properties(buf);hb_shape(font,buf,NULL,0);
 unsigned size;hb_glyph_info_t *gi=hb_buffer_get_glyph_infos(buf,&size);
 printf("%s:", argv[i]);for(int j=0;j<size;j++)printf(" %d",gi[j].codepoint);puts("");
 hb_buffer_destroy(buf);}
}
