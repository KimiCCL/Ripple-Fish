Ripple Fish · Windows 11 x64 双向口译 1.2

下载后双击 Ripple-Fish.exe。首次启动会将模型解压到 %TEMP%\.net\Ripple-Fish，使用本地对话 AI 建议共预留 3 GB 空间。该版本未签名，使用前可与 SHA256.txt 比对。无需安装 Python 或购买 OpenAI API。

自由对话快速开始

将 Hy-MT3-1.8B-Q4_K_M.gguf 和 Ripple-Fish.exe 放在同一个文件夹，保持模型文件名不变。也可以在软件里点「选择模型」指定本次运行使用的文件。「下载模型」会用浏览器打开官方模型下载链接，已下载则无需重复下载。
场景选「自由对话」，勾选「本地对话 AI」。想免费试用时，把「合成声音」改成「本地英文」。启动实时回传，等到显示「本地 AI 就绪」再按住 B。取消「仅预览，手动播报」才能自动播出。切换场景前请先停止字幕和回传。
对方的声音来自会议软件或游戏时，请同时启动对应窗口的字幕，AI 才能参考对方最近说完的英文。只启动回传时，AI 只能参考你之前的中文。最多取近 75 秒内的 3 条文本作为参考，保存在内存，可点「清空上下文」换话题。已进入翻译或播放的语音不会被撤回。停止回传即结束会话。
常用短句和自定词表优先直译，其他内容由本地 AI 翻译。模型加载中、文件校验不符、超出翻译时间或某些数字、术语和否定检查失败时自动用基础翻译。底部显示本句使用的方式。短暂停顿或识别到稳定分句即可播报，长句可能分段。即使模型已就绪，语音识别和翻译仍可能有误，重要金额和日期建议用预览核对。
模型在 CPU 上运行，不需 OpenAI API。选择 Fish Audio 仅用于合成英文语音，仍需 Fish API 额度。字幕、中文语音与对话记录不会作为上下文上传给 Fish。

实时中文字幕（独立运行，不消耗 Fish 额度）

打开游戏或会议后，点「刷新窗口」，选实际播放英语的程序，点「启动字幕」。切回该窗口即可看到透明、鼠标穿透的中文字幕。推荐无边框窗口，独占全屏可能遮挡字幕。切走时悬浮字幕会隐藏，主界面继续更新。只捕获所选进程及其子进程的混音，可能包含音效和同一浏览器其他标签的声音。若语音来自独立聊天程序，请选该程序。

先选场景再启动任一功能。字幕不要求麦克风、虚拟声卡或 Fish 密钥。两路可以同时使用，也能分别停止。

中文转英文回传

1. 英文输出先选耳机。选择本地英文可直接离线试用。选择 Fish Audio 时使用 API 凭据，在 https://fish.audio/app/developers/get-started/ 获取，仅在本机使用，可从同目录 builtin.txt 自动填入。程序调用付费 s3-pro 的低延迟模式（latency=low）。换成自己的声音 ID 或公开链接，确认有使用权，点击试听测速。
2. 需要对方听见时，安装 VB-CABLE（https://vb-audio.com/Cable/）。把真实麦克风选为本程序的麦克风，英文输出改成 CABLE Input。游戏或会议软件的麦克风选 CABLE Output，扬声器保留耳机。
3. 点击启动实时回传，等待就绪。按住 B 说中文，识别到稳定分句或短暂停顿就开始翻译播报，不必先松键。全局按键，切换到其他窗口仍生效。松开即停止收音，只补发未处理的尾句。游戏通话设成语音激活或常开麦，若必须按键通话，请在英文播报期间按住另一个游戏通话键。
4. 可勾选仅预览，检查后点播报英文。点词表可增加常用句，保存为 UTF-8 后重新启动回传。游戏模式试说“你有狼群蓝图吗”。B 是全局快捷键，在其他软件的聊天框打字前请停止回传或改用 F8。

Fish 调用付费 s3-pro 的低延迟档（latency=low），按 Fish API Credits 计费，不再使用 s3-pro-free；账户没有额度时服务会返回 402。密钥只保存在本机窗口或同目录 builtin.txt，原始音频仅在本机处理，Fish 合成时服务会收到英文及必要请求参数。停止回传会释放内存语音缓存。延迟测到首段 PCM 提交本机播放，不含声卡和对方的通话网络。网络、代理及系统负载仍可能影响首段耗时，程序最多等待 45 秒，超时后会取消该句。

源码构建使用 .NET 10 SDK 和 Windows PowerShell，运行 build.ps1。可执行文件附带自包含运行时。加 --check 可测试本地模型、模拟 Fish 流和英文语音到中文字幕的回放。

第三方组件
NAudio.Wasapi 3.4.0 (MIT) https://github.com/naudio/NAudio
.NET 10 Windows Desktop (MIT) https://github.com/dotnet
https://argos-net.com/v1/translate-en_zh-1_9.argosmodel
Python 3.12.10 (PSF) https://python.org
NumPy, PyYAML, setuptools, sherpa-onnx, CTranslate2, sentencepiece，许可见解压目录 runtime
Sherpa-ONNX X-ASR 与 Piper LJSpeech https://github.com/k2-fsa/sherpa-onnx
eSpeak NG 语音数据 (GPLv3+) https://github.com/espeak-ng/espeak-ng
OPUS-MT via Argos Translate, Jörg Tiedemann & Santhosh Thottingal, CC BY 4.0
https://creativecommons.org/licenses/by/4.0/
https://argos-net.com/v1/translate-zh_en-1_9.argosmodel
Fish Audio、VB-CABLE 需单独使用，遵循各自条款。

英文表达
「自由对话」用于日常聊天。「工作沟通」使用简洁、礼貌的口语。「ARC Raiders 弧光猎人」会优先使用报点、交易和撤离等游戏说法。自由对话使用离线翻译，可能出现误听或分句偏差。常用表达可在词表里写一行，例如
我去接个电话=Let me grab this call.


本地 AI 组件
腾讯 Hy-MT3-1.8B-GGUF，Q4_K_M，Apache 2.0
https://huggingface.co/tencent/Hy-MT3-1.8B-GGUF/resolve/02969629feae5b30a9c084179517a5de188f8862/Hy-MT3-1.8B-Q4_K_M.gguf
llama.cpp b13733 (MIT)，Windows x64 CPU，附 LLVM OpenMP 许可
https://github.com/ggml-org/llama.cpp/releases/tag/b13733
构建脚本下载已固定的运行库，GGUF 独立提供。运行 python -m unittest test_dialogue 可执行对话逻辑单元测试。
