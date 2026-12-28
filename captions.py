"""Independent process: mono PCM16 / 16 kHz on stdin, incremental captions on stdout."""
import os, sys, json, re
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
os.environ.update(OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',KMP_AFFINITY='disabled',KMP_TOPOLOGY_METHOD='flat',KMP_BLOCKTIME='0')
import numpy as np
import sentencepiece as sp
import sherpa_onnx as so
import ctranslate2 as ct
from phrases import Comms

class Captions:
    def __init__(self,game):
        self.phrases=Comms(game,[] if game else ['common.txt','work.txt'])
        path='model/translate-en_zh-1_9/'
        self.sp=sp.SentencePieceProcessor(model_file=path+'sentencepiece.model')
        self.mt=ct.Translator(path+'model',device='cpu',compute_type='int8',intra_threads=1)
        p='model/asr/'
        bias=dict(hotwords_file='arc-hotwords.txt',hotwords_score=1.65,modeling_unit='bpe',bpe_vocab='arc-vocab.txt') if game else {}
        self.rec=so.OnlineRecognizer.from_transducer(tokens=p+'tokens.txt',
            encoder=p+'encoder.int8.onnx',decoder=p+'decoder.onnx',joiner=p+'joiner.int8.onnx',
            decoding_method='modified_beam_search',max_active_paths=4,num_threads=1,
            sample_rate=16000,enable_endpoint_detection=True,rule1_min_trailing_silence=1.5,
            rule2_min_trailing_silence=.68,rule3_min_utterance_length=11.,**bias)
        self.stream=self.rec.create_stream()
        self.stream.accept_waveform(16000,np.zeros(7680,dtype=np.float32))
        self.last=''
        self.ticks=0

    def translate(self,s):
        result=self.phrases.match(s,False)
        if result:return result
        text=re.sub(r'\bi\b','I',s.lower())
        src=self.sp.encode(text[:1].upper()+text[1:],out_type=str)
        tokens=self.mt.translate_batch([src],beam_size=2,max_decoding_length=min(120,len(src)*3+10))[0].hypotheses[0]
        return ''.join(tokens).replace('▁','').replace('<unk>','').strip()

    def feed(self,raw):
        self.stream.accept_waveform(16000,np.frombuffer(raw,dtype='<i2').astype(np.float32)/32768)
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
            self.ticks+=1
            end=self.rec.is_endpoint(self.stream)
            src=self.rec.get_result(self.stream).strip()
            if (end or self.ticks>=2 and self.last!=src) and re.search('[a-zA-Z]',src):
                self.last=src
                self.ticks=0
                yield [src,self.translate(src),end]
            if end:
                self.rec.reset(self.stream)
                self.last=''
                self.ticks=0

def run():
    test='check' in sys.argv
    engine=Captions('game' in sys.argv)
    if test:
        assert '静音' in engine.translate('I THINK YOU ARE ON MUTE')
        assert re.search('[一-龥]',engine.translate('Please bring the headphones tomorrow'))
        p='model/tts/'
        model=so.OfflineTtsVitsModelConfig(model=p+'en_US-ljspeech-medium.onnx',tokens=p+'tokens.txt',data_dir=p+'espeak-ng-data')
        tts=so.OfflineTts(so.OfflineTtsConfig(model=so.OfflineTtsModelConfig(vits=model,num_threads=2)))
        a=tts.generate("I think you're on mute.",sid=0,speed=1.04)
        x=np.interp(np.arange(0,len(a.samples),a.sample_rate/16000),np.arange(len(a.samples)),a.samples)
        pcm=(np.clip(x,-1,1)*32000).astype('<i2').tobytes()+bytes(64000)
        rows=[r for i in range(0,len(pcm),1280) for r in engine.feed(pcm[i:i+1280])]
        assert any(not r[2] for r in rows) and any(r[2] and '静音' in r[1] for r in rows),rows
        print(rows[-1])
        return
    print('ready',flush=True)
    while data:=sys.stdin.buffer.read(1280):
        for row in engine.feed(data):print(json.dumps(row),flush=True)

if __name__=='__main__':run()
