using System.Diagnostics;
using System.Text.Json;
using System.Threading.Channels;
using NAudio.CoreAudioApi;
using NAudio.Wave;
using Ripple;

partial class RippleFish {
    readonly Overlay overlay=new();
    readonly System.Windows.Forms.Timer clock=new(){Interval=70};
    ComboBox targets;
    Button listen,rescan;
    Label caption;
    CancellationTokenSource listening;
    Game target;
    long visibleUntil,previewUntil;
    string translated="";
    void AddSubtitles(){
        Hint("英文窗口",25,80);
        targets=C(121,81,369);
        targets.DropDownWidth=525;
        rescan=B("刷新窗口",500,77,104,false,delegate{Scan();});
        listen=B("启动字幕",614,77,121,true,async delegate{await ToggleCaptions();});
        caption=L("先选择游戏或会议窗口。字幕可单独启动，无需麦克风或密钥。",25,116,574,37,green,14,false);
        B("预览字幕",614,118,121,false,delegate{previewUntil=Environment.TickCount64+3200;});
        Rule(162);
        Shown+=delegate{Scan();clock.Start();};
        FormClosing+=delegate{clock.Stop();listening?.Cancel();overlay.Close();};
        clock.Tick+=delegate{
            long now=Environment.TickCount64;
            if(target!=null&&!target.Valid())listening?.Cancel();
            if(now<previewUntil)overlay.Draw(Screen.FromControl(this).WorkingArea,"能听到我说话吗？","",28,0,90);
            else if(now<visibleUntil&&target!=null&&target.Foreground())
                overlay.Draw(target.Area(),translated,"",28,0,90);
            else if(overlay.Visible)overlay.Hide();
        };
    }
    void Scan(){
        var old=(targets.SelectedItem as Game)?.Hwnd;
        targets.Items.Clear();targets.Items.Add("请选择要收听的窗口");
        targets.Items.AddRange(Game.List().ToArray());
        targets.SelectedIndex=Math.Max(0,targets.Items.Cast<object>().ToList().FindIndex(x=>x is Game g&&g.Hwnd==old));
    }
    async Task ToggleCaptions(){
        if(listening!=null){listen.Enabled=false;listening.Cancel();return;}
        if(targets.SelectedItem is not Game g||!g.Valid()){caption.Text="请选择有效窗口，或先刷新窗口列表。";return;}
        if(!OperatingSystem.IsWindowsVersionAtLeast(10,0,20348)){caption.Text="按窗口采音需要 Windows 11。";return;}
        using var cancel=new CancellationTokenSource();
        listening=cancel;target=g;
        targets.Enabled=rescan.Enabled=mode.Enabled=false;
        caption.Text="正在加载本地字幕模型…";listen.Text="停止字幕";
        bool arc=mode.SelectedIndex==1;
        ResetContext();
        void ShowLine(string text,bool live,string finalEnglish){

            UI(delegate{
                if(listening!=cancel||cancel.IsCancellationRequested)return;
                if(ready&&!testing&&enhance.Checked&&finalEnglish!=null){
                    try{Write(new {heard=finalEnglish});}catch(IOException){}
                }
                caption.Text=text;
                if(live){translated=text;visibleUntil=Environment.TickCount64+4500;}
            });
        }
        try{
            await Task.Run(()=>CaptureWindow(folder,g,arc,ShowLine,cancel.Token));
        }catch(Exception e){
            if(!IsDisposed)caption.Text=cancel.IsCancellationRequested?"字幕已停止":"字幕启动或采音失败："+e.Message;
        }finally{
            ResetContext();
            target=null;listening=null;visibleUntil=0;
            if(!IsDisposed){
                targets.Enabled=rescan.Enabled=listen.Enabled=true;
                mode.Enabled=worker==null;listen.Text="启动字幕";overlay.Hide();
            }
        }
    }
    static async Task CaptureWindow(string home,Game g,bool game,Action<string,bool,string> show,CancellationToken stop){
        if(!OperatingSystem.IsWindowsVersionAtLeast(10,0,20348))throw new PlatformNotSupportedException();
        using var link=CancellationTokenSource.CreateLinkedTokenSource(stop);
        var token=link.Token;
        var info=Portable.Engine(home,game?"game":"work","captions.py");
        using var proc=Process.Start(info);
        void Kill(){try{if(!proc.HasExited)proc.Kill();}catch{}}
        using var reg=token.Register(Kill);
        proc.BeginErrorReadLine();
        try{
            if(await proc.StandardOutput.ReadLineAsync(token).AsTask().WaitAsync(TimeSpan.FromSeconds(60),token)!="ready")
                throw new IOException("无法载入英译中模型。");
            var frames=Channel.CreateBounded<byte[]>(new BoundedChannelOptions(60){FullMode=BoundedChannelFullMode.DropOldest,SingleReader=true});
            var stopped=new TaskCompletionSource<Exception>(TaskCreationOptions.RunContinuationsAsynchronously);
            long last=-10000;
            using var loop=await new WasapiRecorderBuilder()
                .WithProcessLoopback(g.Pid,ProcessLoopbackMode.IncludeTargetProcessTree)
                .WithFormat(new WaveFormat(16000,16,1)).WithBufferLength(40).BuildAsync();
            token.ThrowIfCancellationRequested();
            loop.DataAvailable+=(bytes,_,_,_)=>{
                Interlocked.Exchange(ref last,Environment.TickCount64);
                frames.Writer.TryWrite(bytes.ToArray());
            };
            loop.RecordingStopped+=(_,e)=>stopped.TrySetResult(e.Exception??new IOException("所选窗口音频已断开。"));
            loop.StartRecording();
            show("正在收听。切回目标窗口查看透明字幕。",false,null);
            // Feed silence briefly if the source closes its stream at a sentence boundary.
            byte[] quiet=new byte[3200];
            using var pad=new System.Threading.Timer(_=>{
                long gap=Environment.TickCount64-Interlocked.Read(ref last);
                if(gap is >100 and <2000)frames.Writer.TryWrite(quiet);
            },null,100,100);
            async Task SendAudio(){
                await foreach(var data in frames.Reader.ReadAllAsync(token))
                    await proc.StandardInput.BaseStream.WriteAsync(data,token);
            }
            async Task ReadText(){
                while(await proc.StandardOutput.ReadLineAsync(token) is string line){
                    using var json=JsonDocument.Parse(line);
                    string s=json.RootElement[1].GetString();
                    if(!string.IsNullOrWhiteSpace(s))show(s,true,json.RootElement[2].GetBoolean()?json.RootElement[0].GetString():null);
                }
                throw new IOException("字幕引擎已退出。");
            }
            var sendAudio=SendAudio();var readText=ReadText();
            try{
                var first=await Task.WhenAny(sendAudio,readText,stopped.Task);
                if(first==stopped.Task)throw await stopped.Task;
                await first;
            }finally{
                link.Cancel();
                await Task.WhenAll(sendAudio,readText).ConfigureAwait(ConfigureAwaitOptions.SuppressThrowing);
            }
        }finally{Kill();}
    }
}
