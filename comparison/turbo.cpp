#include "whisper.h"
#include <string>
extern "C" whisper_context *load_model(const char *path){
    auto c=whisper_context_default_params();
    c.use_gpu=false;
    return whisper_init_from_file_with_params(path,c);
}
extern "C" const char *recognize(whisper_context *ctx,const float *samples,int n){
    auto p=whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    p.n_threads=4;
    p.language="en";
    p.no_context=true;
    p.no_timestamps=true;
    p.print_progress=p.print_realtime=p.print_timestamps=false;
    p.greedy.best_of=1;
    p.temperature_inc=0;
    if(whisper_full(ctx,p,samples,n)) return nullptr;
    static std::string result;
    result.clear();
    for(int i=0;i<whisper_full_n_segments(ctx);i++) result+=whisper_full_get_segment_text(ctx,i);
    return result.c_str();
}
