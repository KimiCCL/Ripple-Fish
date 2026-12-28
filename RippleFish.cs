using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Windows.Forms;
using System.Web.Script.Serialization;

class RippleFish : Form {
    readonly Color ink=Color.FromArgb(24,41,60), muted=Color.FromArgb(72,99,115),
        green=Color.FromArgb(0,110,94), pale=Color.FromArgb(230,242,241);
    TextBox key,voice,english;
    ComboBox mic,output,mode,hot,provider;
    CheckBox review;
    Label status,source,timing,route,stage;
    Button run,preview,reload,send;
    Process worker;
    bool testing,ready;
    string folder;
    JavaScriptSerializer json=new JavaScriptSerializer();
    Font Face(float size,bool bold){
        return new Font("Microsoft YaHei UI",size,bold?FontStyle.Bold:FontStyle.Regular,GraphicsUnit.Pixel);
    }
    T At<T>(T c,int x,int y,int w,int h) where T:Control {
        c.SetBounds(x,y,w,h);Controls.Add(c);return c;
    }
    Label L(string s,int x,int y,int w,int h,Color co,int size,bool bold){
        return At(new Label{Text=s,Font=Face(size,bold),UseMnemonic=false,ForeColor=co,
            AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft},x,y,w,h);
    }
    void Hint(string t,int x,int y){L(t,x,y,100,28,muted,14,true);}
    Button B(string title,int x,int y,int w,bool strong,EventHandler fn){
        Button b=At(new Button{Text=title,Font=Face(14,true),FlatStyle=FlatStyle.Flat,
            ForeColor=strong?Color.White:green,BackColor=strong?green:pale,Cursor=Cursors.Hand},x,y,w,34);
        b.FlatAppearance.BorderSize=0;b.Click+=fn;return b;
    }
    TextBox TBox(int x,int y,int w){
        return At(new TextBox{BorderStyle=BorderStyle.FixedSingle},x,y,w,28);
    }
    ComboBox C(int x,int y,int w,params string[] options){
        ComboBox c=At(new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList,DropDownHeight=260},x,y,w,27);
        c.Items.AddRange(options);if(options.Length>0)c.SelectedIndex=0;return c;
    }
    void Rule(int y){At(new Panel{BackColor=pale},24,y,712,1);}
    void Open(string name){try{Process.Start(name);}catch{MessageBox.Show("无法打开 "+name);}}
    public RippleFish(string home){
        folder=home;
        SuspendLayout();
        Text="Ripple Fish  ·  中文说话 / 英文回传";
        Font=Face(14,false);AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
        BackColor=Color.White;ForeColor=ink;AutoScroll=true;ClientSize=new Size(760,619);
        FormBorderStyle=FormBorderStyle.FixedSingle;MaximizeBox=false;StartPosition=FormStartPosition.CenterScreen;
        L("Ripple Fish",24,12,210,43,ink,25,true);
        L("中文语音   →   英文回传",223,18,265,35,green,16,true);
        B("词表",515,18,96,false,delegate{Open(Path.Combine(Path.GetDirectoryName(folder),"phrases.txt"));});
        B("虚拟声卡",621,18,115,false,delegate{Open("https://vb-audio.com/Cable/");});
        Rule(65);
        Hint("合成声音",25,81);
        provider=C(121,82,292,"Fish Audio  ·  API 低延迟","本地英文  ·  完全离线");
        Hint("场景",432,81);
        mode=C(490,82,244,"工作与日常","ARC Raiders  弧光猎人");
        Hint("Fish 密钥",25,122);
        key=TBox(121,122,484);key.UseSystemPasswordChar=true;key.MaxLength=1200;
        B("获取密钥",617,118,118,false,delegate{Open("https://fish.audio/app/developers/get-started/");});
        Hint("声音链接",25,161);
        voice=TBox(121,161,484);voice.Text="933563129e564b19a115bedd57b7406a";
        string builtin=Path.Combine(folder,"builtin.txt");
        if(File.Exists(builtin)){
            string[] defaults=File.ReadAllLines(builtin,Encoding.UTF8);
            if(defaults.Length>0)key.Text=defaults[0].Trim();
            if(defaults.Length>1)voice.Text=defaults[1].Trim();
        }
        B("声音库",617,157,118,false,delegate{Open("https://fish.audio/");});
        L("默认使用公开示例音色，可换成自己的链接或 ID。密钥只在本机使用。",121,190,612,26,muted,13,false);
        Rule(225);
        Hint("麦克风",25,240);mic=C(121,240,352);
        hot=C(485,240,102,"F8","F9","F10","F6","F7");
        reload=B("刷新设备",599,237,136,false,delegate{Devices();});
        Hint("英文输出",25,283);output=C(121,283,466);
        preview=B("试听测速",599,279,136,false,delegate{Begin(true);});
        route=L("",121,316,612,27,green,13,false);
        review=At(new CheckBox{Text="先看译文，手动播报"},121,351,225,31);
        run=B("启动回传",533,348,202,true,delegate{if(worker==null)Begin(false);else Stop();});
        Rule(397);
        status=L("准备就绪",25,404,428,35,green,14,true);
        stage=L("",454,404,281,35,muted,14,true);
        source=L("按住快捷键对麦克风说中文。全局按键，切换窗口仍生效。",25,441,709,46,ink,15,false);
        english=TBox(25,499,557);english.MaxLength=600;
        send=B("播报英文",595,495,140,true,delegate{Send();});
        timing=L("首段提交时间不含对方的网络、通话和硬件延迟。",25,548,709,43,muted,14,true);
        timing.BackColor=pale;
        output.SelectedIndexChanged+=delegate{Route();};
        provider.SelectedIndexChanged+=delegate{UpdateControls();};
        Shown+=delegate{
            Rectangle a=Screen.FromControl(this).WorkingArea;
            if(Height>a.Height||Width>a.Width){Size=new Size(Math.Min(a.Width,Width),Math.Min(a.Height,Height));CenterToScreen();}
            Devices();
        };
        FormClosing+=delegate{Stop();};
        ResumeLayout(false);
    }
    Process Create(string arg){
        var si=new ProcessStartInfo(Path.Combine(folder,"runtime","python.exe"),"-I -u -B -X utf8 voice.py "+arg);
        si.WorkingDirectory=folder;si.UseShellExecute=false;si.CreateNoWindow=true;
        si.RedirectStandardInput=true;si.RedirectStandardOutput=true;si.RedirectStandardError=true;
        si.StandardOutputEncoding=Encoding.UTF8;
        return new Process{StartInfo=si};
    }
    bool Virtual(string text){
        string s=text.ToLowerInvariant();
        return s.Contains("cable")||s.Contains("voicemeeter")||s.Contains("virtual")||s.Contains("虚拟");
    }
    void Route(){
        route.Text=Virtual(output.Text)?"接收端的麦克风请选择 CABLE Output 或对应的虚拟录音设备。":"此输出通常只有自己能听见。让对方听到请选 CABLE Input。";
    }
    void Devices(){
        mic.Items.Clear();output.Items.Clear();
        try{
            using(Process p=Create("list")){
                p.Start();
                string s;
                while((s=p.StandardOutput.ReadLine())!=null){
                    string[] pair=json.Deserialize<string[]>(s);
                    ComboBox box=pair[0]=="mic"?mic:output;box.Items.Add(pair[1]);
                    if(box.SelectedIndex<0&&!Virtual(pair[1]))box.SelectedIndex=box.Items.Count-1;
                }
                p.WaitForExit();
                if(p.ExitCode!=0)throw new Exception("设备枚举失败，请检查安装。");
            }
            if(output.SelectedIndex<0&&output.Items.Count>0)output.SelectedIndex=0;
            if(mic.SelectedIndex<0&&mic.Items.Count>0)mic.SelectedIndex=0;
            status.Text="请先选耳机试听，然后切到虚拟线。";
        }catch(Exception e){status.Text=e.Message;}
        Route();UpdateControls();
    }
    void UpdateControls(){
        bool idle=worker==null;
        provider.Enabled=mode.Enabled=mic.Enabled=hot.Enabled=output.Enabled=review.Enabled=reload.Enabled=idle;
        key.Enabled=voice.Enabled=idle&&provider.SelectedIndex==0;
        preview.Enabled=idle&&output.SelectedIndex>=0&&!Virtual(output.Text);
        send.Enabled=ready&&!testing;
        run.Text=idle?"启动回传":testing?"停止试听":"停止回传";
    }
    int Device(ComboBox box){return int.Parse(box.Text.Split(' ')[0]);}
    void Write(object value){
        var s=Convert.ToBase64String(Encoding.UTF8.GetBytes(json.Serialize(value)));
        worker.StandardInput.WriteLine(s);worker.StandardInput.Flush();
    }
    void Send(){
        string t=english.Text.Trim();
        if(t.Length==0||t.Length>600){MessageBox.Show("请填写不超过 600 字符的英文。");return;}
        try{Write(new {say=t});if(review.Checked)english.Clear();}
        catch{Stop();}
    }
    void UI(Action action){
        try{if(!IsDisposed&&IsHandleCreated)BeginInvoke(action);}catch(InvalidOperationException){}
    }
    void Begin(bool test){
        if(output.SelectedIndex<0||(!test&&mic.SelectedIndex<0)){MessageBox.Show("请选择设备");return;}
        if(!test&&Virtual(mic.Text)){MessageBox.Show("请选择真实麦克风。");return;}
        if(test&&Virtual(output.Text)){MessageBox.Show("试听请先选择耳机。");return;}
        if(provider.SelectedIndex==0&&(key.Text.Trim()==""||voice.Text.Trim()=="")){MessageBox.Show("请填写 Fish 密钥和声音 ID，或选择本地英文。");return;}
        try{
            testing=test;ready=false;status.Text="正在启动…";stage.Text="";english.Clear();
            Process p=Create("run");worker=p;
            p.Start();
            Write(new {key=provider.SelectedIndex==0?key.Text:"",voice=voice.Text,fish=provider.SelectedIndex==0,
                mic=test?0:Device(mic),vk=111+int.Parse(hot.Text.Substring(1)),game=mode.SelectedIndex==1,
                review=review.Checked,preview=test, @out=Device(output)});
            UpdateControls();
            var thread=new System.Threading.Thread(new System.Threading.ThreadStart(delegate{
                string detail="";
                try{
                    var errors=new StringBuilder();
                    p.ErrorDataReceived+=delegate(object sender,DataReceivedEventArgs e){
                        if(e.Data==null)return;
                        lock(errors){
                            errors.AppendLine(e.Data);
                            if(errors.Length>4000)errors.Remove(0,errors.Length-4000);
                        }
                    };
                    p.BeginErrorReadLine();
                    string s;
                    while((s=p.StandardOutput.ReadLine())!=null){
                        string[] rec=json.Deserialize<string[]>(s);
                        UI(delegate{if(worker==p)Receive(rec[0],rec[1]);});
                    }
                    lock(errors){
                        string[] rows=errors.ToString().Split(new char[]{'\r','\n'},StringSplitOptions.RemoveEmptyEntries);
                        for(int i=rows.Length-1;i>=0;i--){
                            if(rows[i].Trim().Length>0){detail=rows[i].Trim();break;}
                        }
                    }
                    int cut=detail.IndexOf(": ");
                    if(cut>0&&cut<60)detail=detail.Substring(cut+2);
                }catch{}
                UI(delegate{
                    if(worker==p){
                        worker=null;ready=false;stage.Text="引擎已退出";
                        if(detail.Length>0){status.Text="引擎启动失败";source.Text="引擎错误："+detail;}
                        UpdateControls();p.Dispose();
                    }
                });
            }));
            thread.IsBackground=true;thread.Start();
        }catch(Exception e){Stop();MessageBox.Show(e.Message);}
    }
    void Receive(string kind,string value){
        if(kind=="ready"){ready=true;status.Text=value;UpdateControls();}
        if(kind=="micstate")status.Text=value;
        if(kind=="source")source.Text=value;
        if(kind=="metric")timing.Text=value;
        if(kind=="english")english.Text=value;
        if(kind=="draft"){english.Text=(english.Text+" "+value).Trim();stage.Text="检查后点播报英文";}
        if(kind=="stage"){stage.Text=value;if(testing&&value=="已播完"){Stop();status.Text="试听完成";}}
        if(kind=="error"){
            if(testing)Stop();
            source.Text=value;status.Text="本句未完整播出";stage.Text="";
        }
    }
    void Stop(){
        var p=worker;worker=null;ready=false;
        if(p!=null){try{if(!p.HasExited)p.Kill();}catch{}p.Dispose();}
        status.Text="已停止";stage.Text="";UpdateControls();
    }
}
