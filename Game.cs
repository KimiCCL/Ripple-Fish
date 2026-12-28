using System.Runtime.InteropServices;
using System.Text;

namespace Ripple;
record Game(nint Hwnd, uint Pid, string Name)
{
    public override string ToString() => $"{Name}   ·   {Pid}";
    public bool Valid()=>IsWindow(Hwnd) && ProcessId(Hwnd)==Pid;
    public bool Foreground()=>ProcessId(GetForegroundWindow())==Pid;
    static uint ProcessId(nint h){GetWindowThreadProcessId(h,out var p); return p;}
    public static bool KeyHeld(Keys key)=>(GetAsyncKeyState((int)key)&0x8000)!=0;
    public Rectangle Area()
    {
        Point p = default;
        if(!GetClientRect(Hwnd,out var size) || !ClientToScreen(Hwnd,ref p) || IsIconic(Hwnd)) return Rectangle.Empty;
        return new Rectangle(p,size.Size);
    }
    public static List<Game> List()
    {
        List<Game> result=[];
        EnumWindows((h,_)=>{
            var pid=ProcessId(h);
            if(!IsWindowVisible(h) || pid==0 || pid==Environment.ProcessId) return true;
            var name=new StringBuilder(260);
            if(GetWindowText(h,name,260)>0 && name.ToString()!="Program Manager") result.Add(new(h,pid,name.ToString()));
            return true;
        },0);
        return result;
    }
    delegate bool Enumerate(nint h,nint data);
    [DllImport("user32")] static extern bool EnumWindows(Enumerate cb,nint p);
    [DllImport("user32")] static extern bool IsWindowVisible(nint h);
    [DllImport("user32")] static extern bool IsWindow(nint h);
    [DllImport("user32")] static extern bool IsIconic(nint h);
    [DllImport("user32",CharSet=CharSet.Unicode)] static extern int GetWindowText(nint h,StringBuilder s,int max);
    [DllImport("user32")] static extern uint GetWindowThreadProcessId(nint h,out uint pid);
    [DllImport("user32")] static extern nint GetForegroundWindow();
    [DllImport("user32")] static extern bool GetClientRect(nint h,out Rectangle r);
    [DllImport("user32")] static extern bool ClientToScreen(nint h,ref Point pt);
    [DllImport("user32")] static extern short GetAsyncKeyState(int key);
}
