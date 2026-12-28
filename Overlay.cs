using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

namespace Ripple;

// A small per-pixel alpha layer. No hooks, injected code, screen copies or input focus.
sealed class Overlay : Form
{
    public Overlay()
    {
        FormBorderStyle = FormBorderStyle.None;
        ShowInTaskbar = false;
        StartPosition = FormStartPosition.Manual;
        TopMost = true;
        AutoScaleMode = AutoScaleMode.None;
    }
    protected override bool ShowWithoutActivation => true;
    protected override CreateParams CreateParams
    {
        get
        {
            var p = base.CreateParams;
            p.ExStyle |= 0x80000 | 0x20 | 0x08000000 | 0x80;
            return p;
        }
    }

    (Rectangle, string,string,int,int,int) previous;
    public void Draw(Rectangle area, string text, string voice, int scale, int position, int opacity)
    {
        if (area.Width < 240 || area.Height<120 || text.Length + voice.Length == 0)
        {
            if(Visible) Hide();
            return;
        }
        var state=(area,text,voice,scale,position,opacity);
        if (state==previous && Visible) return;
        previous=state;
        int font=Math.Clamp((int)Math.Round(area.Height/1080.0*scale),16,80);
        int w=(int)(area.Width*0.72), h=font*5;
        var loc=new Point(area.X+(area.Width-w)/2,area.Y+ (position==0 ? (int)(area.Height*.88)-h :
                            position==1 ? (int)(area.Height*.05) : (int)(area.Height*.7)-h));
        using var bmp = new Bitmap(w,h,PixelFormat.Format32bppPArgb);
        using (var g=Graphics.FromImage(bmp))
        {
            g.SmoothingMode=SmoothingMode.AntiAlias;
            using var face = new Font("Microsoft YaHei UI",font,FontStyle.Bold,GraphicsUnit.Pixel);
            using var family=face.FontFamily;
            void Stroke(string s, float size, float center, Color color)
            {
                if(string.IsNullOrWhiteSpace(s))return;
                using var path = new GraphicsPath();
                path.AddString(s,family,(int)FontStyle.Bold,size,PointF.Empty,StringFormat.GenericTypographic);
                var bounds=path.GetBounds();
                using var move=new Matrix();
                move.Translate((w-bounds.Width)/2-bounds.Left,center-bounds.Height/2-bounds.Top);
                path.Transform(move);
                using var pen=new Pen(Color.FromArgb(215,6,10,14),Math.Max(2.6f,size*.13f)){LineJoin=LineJoin.Round};
                using var brush=new SolidBrush(color);
                g.DrawPath(pen,path);
                g.FillPath(brush,path);
            }
            int per=Math.Max(5,(w-10)/font);
            if(text.Length>per*2)text=text[^(per*2)..];
            var n=Math.Max(0,text.Length-per);
            if(n>0 && char.IsLowSurrogate(text[n])) n--;
            float bottom=position==1 ? (n>0?font*3.9f:font*2.5f) : font*4.1f;
            Stroke(text[..n],font,bottom-font*1.38f,Color.White);
            Stroke(text[n..],font,bottom,Color.White);
            Stroke(voice,font*.7f,bottom-(n==0?1.25f:2.65f)*font,Color.FromArgb(103,255,215));
        }
        var screen=GetDC(0);
        var dc=CreateCompatibleDC(screen);
        var dib=bmp.GetHbitmap(Color.FromArgb(0));
        var old=SelectObject(dc,dib);
        try
        {
            var src=Point.Empty;
            var size=new Size(w,h);
            Blend blend=new(){Alpha=(byte)(255*opacity/100),Format=1};
            UpdateLayeredWindow(Handle,screen,ref loc,ref size,dc,ref src,0,ref blend,2);
            if (!Visible) Show();
            SetWindowPos(Handle,-1,loc.X,loc.Y,w,h,0x10|0x40);
        }
        finally
        {
            SelectObject(dc,old);
            DeleteObject(dib);
            DeleteDC(dc);
            ReleaseDC(0,screen);
        }
    }

    [StructLayout(LayoutKind.Sequential,Pack=1)] struct Blend { public byte Operation,Flags,Alpha,Format; }
    [DllImport("user32")] static extern nint GetDC(nint hwnd);
    [DllImport("user32")] static extern int ReleaseDC(nint hwnd,nint dc);
    [DllImport("gdi32")] static extern nint CreateCompatibleDC(nint screen);
    [DllImport("gdi32")] static extern nint SelectObject(nint dc,nint o);
    [DllImport("gdi32")] static extern bool DeleteDC(nint dc);
    [DllImport("gdi32")] static extern bool DeleteObject(nint o);
    [DllImport("user32")] static extern bool UpdateLayeredWindow(nint hwnd,nint screen,ref Point p,ref Size size,nint dc,ref Point src,int key,ref Blend blend,int flags);
    [DllImport("user32")] static extern bool SetWindowPos(nint hwnd,nint after,int x,int y,int width,int height,int flags);
}
