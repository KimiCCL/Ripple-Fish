using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Reflection;
using System.IO.Compression;
using System.Windows.Forms;
using System.Threading;
public class Portable {
    static void Cleanup(string root,string home){
        try{
            foreach(Process p in Process.GetProcessesByName("Ripple-Fish")){
                if(p.Id!=Process.GetCurrentProcess().Id)return;
            }
            foreach(Process p in Process.GetProcessesByName("python")){
                try{if(p.MainModule.FileName.StartsWith(root,StringComparison.OrdinalIgnoreCase))return;}
                catch{}
            }
            foreach(string dir in Directory.GetDirectories(root,"app-*")){
                if(string.Equals(Path.GetFullPath(dir),Path.GetFullPath(home),StringComparison.OrdinalIgnoreCase))continue;
                try{Directory.Delete(dir,true);}catch{}
            }
        }catch{}
    }
    static string Prepare(){
        var first=Assembly.GetExecutingAssembly();
        string root=Environment.GetEnvironmentVariable("RIPPLEFISH_HOME");
        if(string.IsNullOrEmpty(root))root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"RippleFish");
        else root=Path.GetFullPath(root);
        string build=first.ManifestModule.ModuleVersionId.ToString("N");
        string home=Path.Combine(root,"app-"+build);
        string dict=Path.Combine(root,"phrases.txt");
        Directory.CreateDirectory(root);
        using(var mutex=new Mutex(false,"Local\\RippleFish_"+build)){
            try{if(!mutex.WaitOne(TimeSpan.FromMinutes(3)))throw new TimeoutException("等待解压超时。");}
            catch(AbandonedMutexException){}
            try{
                if(!File.Exists(dict))File.WriteAllText(dict,"# 保存后重启回传。去掉示例前的井号即可启用。\r\n# 我确认后给你答复=Let me check and get back to you.\r\n",Encoding.UTF8);
                if(!Directory.Exists(home)){
                    string temp=home+"."+Guid.NewGuid().ToString("N")+".tmp";
                    Directory.CreateDirectory(temp);
                    try{
                        using(Stream data=first.GetManifestResourceStream("OfflineBundle"))
                        using(var archive=new ZipArchive(data,ZipArchiveMode.Read)){
                            archive.ExtractToDirectory(temp);
                        }
                        if(!File.Exists(Path.Combine(temp,"voice.py")) || !File.Exists(Path.Combine(temp,"runtime","python.exe")))throw new IOException("离线包不完整");
                        Directory.Move(temp,home);
                    }finally{
                        if(Directory.Exists(temp))Directory.Delete(temp,true);
                    }
                }
                Cleanup(root,home);
            }finally{mutex.ReleaseMutex();}
        }
        return home;
    }
    static int Test(string home,string command){
        var si=new ProcessStartInfo(Path.Combine(home,"runtime","python.exe"),"-I -B -u -X utf8 voice.py "+command);
        si.WorkingDirectory=home;si.UseShellExecute=false;si.CreateNoWindow=true;
        si.RedirectStandardOutput=true;si.RedirectStandardError=true;si.StandardOutputEncoding=Encoding.UTF8;
        using(var p=Process.Start(si)){
            var output=p.StandardOutput.ReadToEndAsync();
            var error=p.StandardError.ReadToEndAsync();
            if(!p.WaitForExit(120000)){p.Kill();return 124;}
            File.AppendAllText(Path.Combine(home,"check.txt"),output.Result+"\r\n"+error.Result);
            return p.ExitCode;
        }
    }
    static void SaveCheckError(string home,string text){
        string overrideRoot=Environment.GetEnvironmentVariable("RIPPLEFISH_HOME");
        string[] paths={
            string.IsNullOrEmpty(home)?null:Path.Combine(home,"check-error.txt"),
            string.IsNullOrEmpty(overrideRoot)?null:Path.Combine(overrideRoot,"RippleFishCheck.txt"),
            Path.Combine(Path.GetTempPath(),"RippleFishCheck.txt"),
            Path.Combine(AppDomain.CurrentDomain.BaseDirectory,"RippleFishCheck.txt")
        };
        foreach(string path in paths){
            if(string.IsNullOrEmpty(path))continue;
            try{Directory.CreateDirectory(Path.GetDirectoryName(path));File.WriteAllText(path,text,Encoding.UTF8);}catch{}
        }
    }
    [STAThread] public static int Main(string[] args){
        bool check=args.Length==1 && args[0]=="--check";
        string home=null;
        try{
            home=Prepare();
            if(check){
                int result=Test(home,"check");
                return result==0?Test(home,"list"):result;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new RippleFish(home));
            return 0;
        }catch(Exception e){
            if(check)SaveCheckError(home,e.ToString());
            else MessageBox.Show(e.Message,"Ripple Fish 启动失败");
            return 1;
        }
    }
}