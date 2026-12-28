Ripple Fish · Windows 11 x64 个人语音回传

下载并解压完整压缩包，双击 Ripple-Fish.exe。首次启动会将模型解压到 %LOCALAPPDATA%\RippleFish，预留 2 GB 空间。该版本未签名，使用前可与 SHA256.txt 比对。无需安装 Python 或购买 OpenAI API。

1. 英文输出先选耳机。选择本地英文可直接离线试用。选择 Fish Audio 时使用 API 凭据，在 https://fish.audio/app/developers/get-started/ 获取，仅在本机使用，可从同目录 builtin.txt 自动填入。程序调用付费 s3-pro 的低延迟模式（latency=low）。换成自己的声音 ID 或公开链接，确认有使用权，点击试听测速。
2. 需要对方听见时，安装 VB-CABLE（https://vb-audio.com/Cable/）。把真实麦克风选为本程序的麦克风，英文输出改成 CABLE Input。游戏或会议软件的麦克风选 CABLE Output，扬声器保留耳机。
3. 启动回传，等待就绪。按住 F8 说中文再松开。全局按键，切换到其他窗口仍生效。长句有停顿时可能按分句提前播报。游戏通话设成语音激活或常开麦，若必须按键通话，请在英文播报期间按住另一个游戏通话键。
4. 可选先看译文，检查后点播报英文。点词表可增加常用句，保存为 UTF-8 后重新启动回传。游戏模式试说“你有狼群蓝图吗”。旧版可另开透明字幕，请关闭旧版回传以免重复播报。

Fish 调用付费 s3-pro 的低延迟档（latency=low），按 Fish API Credits 计费，不再使用 s3-pro-free；账户没有额度时服务会返回 402。密钥只保存在本机窗口或同目录 builtin.txt，原始音频仅在本机处理，Fish 合成时服务会收到英文及必要请求参数。停止回传会释放内存语音缓存。延迟测到首段 PCM 提交本机播放，不含声卡和对方的通话网络。网络、代理及系统负载仍可能影响首段耗时，程序最多等待 45 秒，超时后会取消该句。

第三方组件
Python 3.12.10 (PSF) https://python.org
NumPy, PyYAML, setuptools, sherpa-onnx, CTranslate2, sentencepiece，许可见解压目录 runtime
Sherpa-ONNX X-ASR 与 Piper LJSpeech https://github.com/k2-fsa/sherpa-onnx
eSpeak NG 语音数据 (GPLv3+) https://github.com/espeak-ng/espeak-ng
OPUS-MT via Argos Translate, Jörg Tiedemann & Santhosh Thottingal, CC BY 4.0
https://creativecommons.org/licenses/by/4.0/
https://argos-net.com/v1/translate-zh_en-1_9.argosmodel
Fish Audio、VB-CABLE 需单独使用，遵循各自条款。
