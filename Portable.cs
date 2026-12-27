using System;
using System.IO;
using System.Text;
using System.Diagnostics;
using System.Reflection;
using System.IO.Compression;
using System.Windows.Forms;
using System.Threading;
public class Portable {
    static string Prepare(){
        var first=Assembly.GetExecutingAssembly();
        string root=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"RippleFish");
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
    [STAThread] public static int Main(string[] args){
        bool check=args.Length==1 && args[0]=="--check";
        try{
            string home=Prepare();
            if(check){
                int result=Test(home,"check");
                return result==0?Test(home,"list"):result;
            }
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new RippleFish(home));
            return 0;
        }catch(Exception e){
            if(check)File.WriteAllText(Path.Combine(Path.GetTempPath(),"RippleFishCheck.txt"),e.ToString());
            else MessageBox.Show(e.Message,"Ripple Fish 启动失败");
            return 1;
        }
    }
}