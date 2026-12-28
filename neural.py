"""One local CPU translation worker. Only stdin/stdout, never an HTTP server.
ABI is pinned to llama.cpp b13733 x64. No libraries are loaded from the model folder.
"""
import ctypes as C
import json
import os
from pathlib import Path
import re
import sys
import time

ptr, i32, flag, string = C.c_void_p, C.c_int32, C.c_bool, C.c_char_p

# Opaque tail bytes are left at the exact defaults returned by llama.cpp.
# Sizes and offsets are checked against b13733/include/llama.h.
class ModelParams(C.Structure):
    _fields_ = [("devices",ptr), ("overrides",ptr), ("gpu_layers",i32),
                ("reserved",C.c_ubyte * 60)]


class ContextParams(C.Structure):
    _fields_ = [(k,i32) for k in ("ctx","batch","ubatch","seq","rs","out","out_seq","threads","batch_threads")] + [
        ("reserved",C.c_ubyte*156), ("_align",C.c_uint64*0)]


class Batch(C.Structure):
    _fields_ = [("count",i32)] + [(k,ptr) for k in ("tokens","embd","pos","n_seq","seq","logits")]


assert (C.sizeof(ModelParams),C.sizeof(ContextParams),C.sizeof(Batch))==(80,192,56)


def bind(lib,name,restype,*args):
    f=getattr(lib,name)
    f.restype=restype
    f.argtypes=args
    return f


class LocalMT:
    def __init__(self, path, threads, native=None):
        if sys.platform=="win32":
            native=(Path(__file__).resolve().parent / "native")
            self.path_cookie=os.add_dll_directory(str(native))
            core=C.CDLL(str(native/"ggml.dll"))
            lib=C.CDLL(str(native/"llama.dll"))
        else:
            native=Path(native or os.environ["RIPPLE_LLAMA_DIR"]).resolve()
            core=C.CDLL(str(native/"libggml.so"))
            lib=C.CDLL(str(native/"libllama.so"))
        bind(core,"ggml_backend_load_all_from_path",None,string)(str(native).encode())
        bind(lib,"llama_backend_init",None)()
        model_p=bind(lib,"llama_model_default_params",ModelParams)()
        model_p.gpu_layers=0
        self.model=bind(lib,"llama_model_load_from_file",ptr,string,ModelParams)(str(path).encode(),model_p)
        if not self.model:
            raise RuntimeError("model load failed")
        self.vocab=bind(lib,"llama_model_get_vocab",ptr,ptr)(self.model)
        context_p=bind(lib,"llama_context_default_params",ContextParams)()
        context_p.ctx=1024
        context_p.batch=context_p.ubatch=512
        context_p.threads=context_p.batch_threads=min(8,max(1,threads))
        self.ctx=bind(lib,"llama_init_from_model",ptr,ptr,ContextParams)(self.model,context_p)
        if not self.ctx:
            raise RuntimeError("context creation failed")
        self.sampler=bind(lib,"llama_sampler_init_greedy",ptr)()
        self.mem=bind(lib,"llama_get_memory",ptr,ptr)(self.ctx)
        self.tokenize=bind(lib,"llama_tokenize",i32,ptr,string,i32,ptr,i32,flag,flag)
        self.piece=bind(lib,"llama_token_to_piece",i32,ptr,i32,ptr,i32,i32,flag)
        self.end=bind(lib,"llama_vocab_is_eog",flag,ptr,i32)
        self.clear=bind(lib,"llama_memory_clear",None,ptr,flag)
        self.truncate=bind(lib,"llama_memory_seq_rm",flag,ptr,i32,i32,i32)
        self.batch=bind(lib,"llama_batch_get_one",Batch,ptr,i32)
        self.decode=bind(lib,"llama_decode",i32,ptr,Batch)
        self.sample=bind(lib,"llama_sampler_sample",i32,ptr,ptr,i32)
        self.free_sampler=bind(lib,"llama_sampler_free",None,ptr)
        self.free_ctx=bind(lib,"llama_free",None,ptr)
        self.free_model=bind(lib,"llama_model_free",None,ptr)
        self.cache=[]

    def close(self):
        self.free_sampler(self.sampler)
        self.free_ctx(self.ctx)
        self.free_model(self.model)

    def generate(self,prompt,timeout=10,max_tokens=160):
        stop=time.monotonic()+timeout
        raw=("<｜hy_begin▁of▁sentence｜><｜hy_User｜>"+prompt.replace("<｜","＜｜")+
             "<｜hy_Assistant｜>").encode("utf-8")
        ids=(i32*512)()
        n=self.tokenize(self.vocab,raw,len(raw),ids,512,False,True)
        if n<=0:
            return ""
        # Reuse an exact instruction prefix. The decoder never sees text from
        # previous conversations unless explicitly supplied as context.
        same=0
        while same<min(len(self.cache),n-1) and ids[same]==self.cache[same]:
            same+=1
        if not same or not self.truncate(self.mem,0,same,-1):
            self.clear(self.mem,False)
            same=0
        self.cache=[]
        if self.decode(self.ctx,self.batch(C.byref(ids,4*same),n-same)):
            return ""
        buf=C.create_string_buffer(512)
        output=bytearray()
        token=i32()
        for _ in range(max_tokens):
            if time.monotonic()>stop:
                return ""
            token.value=self.sample(self.sampler,self.ctx,-1)
            if self.end(self.vocab,token):
                self.cache=list(ids[:n])
                return output.decode("utf-8","replace").strip()
            length=self.piece(self.vocab,token,buf,len(buf),0,False)
            if length<0:
                return ""
            output.extend(buf.raw[:length])
            if self.decode(self.ctx,self.batch(C.byref(token),1)):
                return ""
        return ""


def prompt_for(text, mode="casual", terms=(), previous=""):
    style={"work":"同事间简洁得体的英语口语，礼貌但不生硬",
           "casual":"朋友聊天的日常英语，简短、自然、准确",
           "game":"多人游戏队友间简短自然的英语口语"}[mode]
    prefix=f"将以下话语翻译成英语，风格为【{style}】。保留原意、数字和否定。只输出译文，不要回答问题。"
    if terms:
        prefix+="\n参考下面的翻译："+"；".join(f"{a}翻译成{b}" for a,b in terms[:6])
    if previous:
        prefix+="\n【背景信息，仅供理解，不翻译】\n"+previous[-140:]+"\n【待翻译文本】"
    return prefix+"\n\n"+text


def run():
    model=LocalMT(os.environ['RIPPLE_GGUF'],int(os.environ.get("RIPPLE_THREADS","3")))
    try:
        if not model.generate(prompt_for("你好",os.environ.get('RIPPLE_STYLE','casual')),timeout=30,max_tokens=40):
            raise RuntimeError("model warmup failed")
        print('{"ready":true}',flush=True)
        for line in sys.stdin:
            item=json.loads(line)
            try:
                timeout=item.pop("budget",5)
                n=min(260, max(52, len(item["text"])*3+16))
                output=model.generate(prompt_for(**item), timeout=timeout, max_tokens=n)
            except (ValueError,RuntimeError,KeyError):
                output=""
            print(json.dumps({"result":output},ensure_ascii=True),flush=True)
    finally:
        model.close()


if __name__=="__main__":
    run()
