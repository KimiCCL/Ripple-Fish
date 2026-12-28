import re, hashlib, json, sys, zipfile, tarfile, urllib.request, tempfile, shutil, os, time
from pathlib import Path
root=Path.cwd()
headers={'User-Agent':'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36','Accept':'*/*'}
def info(msg):
    print(msg,flush=True)
def download(url,name,sha):
    target=root/'downloads'/name
    target.parent.mkdir(exist_ok=True)
    for attempt in range(4):
        if not target.exists():
            info('下载 '+name)
            part=target.with_suffix('.part')
            try:
                request=urllib.request.Request(url,headers=headers)
                with urllib.request.urlopen(request,timeout=60) as src,part.open('wb') as dest:
                    shutil.copyfileobj(src,dest,1024*1024)
                part.replace(target)
            except OSError as error:
                info('下载失败（第 %d 次）：%s'%(attempt+1,error))
                if attempt==3:raise
                time.sleep(min(2**attempt,10))
                continue
        with target.open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()==sha:return target
        info('校验失败，删除重下：'+name)
        target.unlink()
    raise ValueError('下载未通过校验 '+name)
def wheel(package,version):
    url='https://pypi.org/pypi/'+package+'/'+version+'/json'
    with urllib.request.urlopen(urllib.request.Request(url,headers=headers),timeout=40) as response:
        docs=json.load(response)
    candidates=[d for d in docs['urls'] if d['filename'].endswith(('-cp312-cp312-win_amd64.whl','-py3-none-win_amd64.whl','-py3-none-any.whl','-py2.py3-none-any.whl','-cp312-abi3-win_amd64.whl'))]
    if not candidates:
        candidates=[d for d in docs['urls'] if re.search(r'-cp3(?:[6-9]|1[0-2])-abi3-win_amd64\.whl$',d['filename'])]
    if not candidates:raise ValueError('找不到 Windows Python 3.12 包 '+package)
    d=candidates[0]
    if not d['url'].startswith('https://files.pythonhosted.org/'):raise ValueError('来源异常')
    with zipfile.ZipFile(download(d['url'],d['filename'],d['digests']['sha256'])) as z:
        z.extractall('runtime')
        for f in z.namelist():
            m=re.match(r'[^/]+\.data/(?:purelib|platlib)/(.+)$',f)
            if m and not f.endswith('/'):
                dst=root/'runtime'/m[1]
                if not dst.resolve().is_relative_to((root/'runtime').resolve()):raise ValueError('路径异常')
                dst.parent.mkdir(exist_ok=True,parents=True)
                shutil.copyfile(root/'runtime'/f,dst)
for item in ['setuptools==78.1.1','numpy==1.26.4','PyYAML==6.0.3','ctranslate2==4.6.3','sentencepiece==0.2.1','sherpa-onnx-core==1.13.8','sherpa-onnx==1.13.8']:
    wheel(*item.split('=='))
model=root/'model'
model.mkdir(exist_ok=True)
oldpath=Path(sys.argv[1]) if len(sys.argv)>1 else None
base='https://github.com/k2-fsa/sherpa-onnx/releases/download/'
for key,url,sha in [
 ('asr',base+'asr-models/sherpa-onnx-x-asr-160ms-streaming-zipformer-transducer-zh-en-int8-2026-06-05.tar.bz2','bdf2c0f2474d34bf479871b0f298c74a6f6bf15f24a492dc5401aa3041811915'),
 ('translate-en_zh-1_9','https://argos-net.com/v1/translate-en_zh-1_9.argosmodel','433e7c4f034d87fbe2353161e05f18646d7999452f801a4e1f0378522b9850ab'),
 ('translate-zh_en-1_9','https://argos-net.com/v1/translate-zh_en-1_9.argosmodel','62e7af5a3a48b530e47b7b3e5c78c2de79073ecd815750d2bf3ab35b4a67da2d'),
 ('tts',base+'tts-models/vits-piper-en_US-ljspeech-medium-int8.tar.bz2','24dc3bd77dd48c291e52c297878d3437c9492f245d823d7f6a06c4bbb67f4b6b')]:
    folder=model/key
    if folder.is_dir():continue
    if oldpath and (oldpath/key).is_dir():
        info('复用本地模型 '+key)
        with tempfile.TemporaryDirectory(dir=root) as tmp:
            copy=Path(tmp)/key
            shutil.copytree(oldpath/key,copy)
            copy.rename(folder)
        continue
    f=download(url,url.split('/')[-1],sha)
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        if f.suffix=='.argosmodel':
            with zipfile.ZipFile(f) as z:z.extractall(tmp,[name for name in z.namelist() if '/stanza/' not in name])
            origin=Path(tmp)/key
        else:
            with tarfile.open(f) as archive:archive.extractall(tmp,filter='data')
            origin=Path(tmp)/f.name.removesuffix('.tar.bz2')
        origin.rename(folder)
info('本地组件准备完毕')
archive='llama-b13733-bin-win-cpu-x64.zip'
llama=download('https://github.com/ggml-org/llama.cpp/releases/download/b13733/'+archive,
               archive,'0fe30e1333eaf1ffa085372efd5b1830edf431259450a5ce5db07f465c0b0c68')
with zipfile.ZipFile(llama) as z:
    z.extractall('native',[f for f in z.namelist() if f.startswith('ggml-cpu-') or
                  f in ('ggml.dll','ggml-base.dll','llama.dll','libomp.dll','LICENSE-LLVM-OpenMP')])
