using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Windows.Forms;
internal class Portable {
    internal static readonly string Root=Environment.GetEnvironmentVariable("RIPPLEFISH_HOME")??Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"RippleFish");
    internal static readonly string Dictionary=Path.Combine(Root,"phrases.txt");
    internal static string Home(){
        Directory.CreateDirectory(Root);
        if(!File.Exists(Dictionary))File.WriteAllText(Dictionary,"# 保存后重启回传。去掉示例前的井号即可启用。\r\n# 我确认后给你答复=Let me check and get back to you.\r\n",Encoding.UTF8);
#pragma warning disable IL3000
        string path=Path.GetDirectoryName(typeof(Portable).Assembly.Location);
#pragma warning restore IL3000
        foreach(var d in new[]{path, AppContext.BaseDirectory}){
            if(!string.IsNullOrEmpty(d)&&File.Exists(Path.Combine(d,"voice.py"))&&File.Exists(Path.Combine(d,"runtime","python.exe")))return d;
        }
        throw new IOException("离线组件不完整，请重新下载程序。");
    }
    internal static ProcessStartInfo Engine(string home,string command,string script="voice.py"){
        var si=new ProcessStartInfo(Path.Combine(home,"runtime","python.exe"),"-I -B -u -X utf8 "+script+" "+command);
        si.WorkingDirectory=home;si.UseShellExecute=false;si.CreateNoWindow=true;
        si.RedirectStandardInput=true;si.RedirectStandardOutput=true;si.RedirectStandardError=true;
        si.StandardInputEncoding=new UTF8Encoding(false);si.StandardOutputEncoding=Encoding.UTF8;si.StandardErrorEncoding=Encoding.UTF8;
        si.Environment["RIPPLE_DICTIONARY"]=Dictionary;
        si.Environment.Remove("FISH_API_KEY");
        return si;
    }
    static int Test(string home,string command,string script="voice.py"){
        using(var p=Process.Start(Engine(home,command,script))){
            var output=p.StandardOutput.ReadToEndAsync();var error=p.StandardError.ReadToEndAsync();
            if(!p.WaitForExit(120000)){p.Kill();return 124;}
            File.AppendAllText(Path.Combine(Root,"check.txt"),output.Result+"\r\n"+error.Result);
            return p.ExitCode;
        }
    }
    [STAThread] public static int Main(string[] args){
        bool check=args.Length==1 && args[0]=="--check";
        try{
            string home=Home();
            if(check){
                int result=Test(home,"check");
                if(result!=0)return result;
                result=Test(home,"check","captions.py");
                return result==0?Test(home,"list"):result;
            }
            ApplicationConfiguration.Initialize();
            Application.Run(new RippleFish(home));
            return 0;
        }catch(Exception e){
            if(check)File.WriteAllText(Path.Combine(Path.GetTempPath(),"RippleFishCheck.txt"),e.ToString());
            else MessageBox.Show(e.Message,"Ripple Fish 启动失败");
            return 1;
        }
    }
}
