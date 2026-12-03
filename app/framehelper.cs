// 인사랑 스케줄러 — 제목줄을 직접 그리는(frameless) 창을 '보통 창'처럼 동작하게 하는 도우미.
//
// 파이썬이 아니라 C#(.NET) 코드로 창 메시지를 처리하므로 화면(UI) 스레드에서 파이썬이
// 돌지 않는다(예전 멈춤 원인 회피). 빌드 때 csc 로 framehelper.dll 로 컴파일해 exe 에 넣는다.
//
//  - 윈도우 제목줄은 없앰(WM_NCCALCSIZE 에서 위쪽 틀 0) — 맨 윗줄은 HTML 이 그림
//  - 좌·우·아래에는 보이지 않는 크기 조절 틀을 남김 → 가장자리를 끌어 크기 조절
//    위쪽·위 모서리는 HTML 손잡이(.rz) → BeginResize() 로 같은 기본 크기 조절
//  - 최소 크기 제한(WM_GETMINMAXINFO), 최대화·Win+방향키 창 붙이기, 최소화 애니메이션
//  - BeginDrag(): HTML 맨 윗줄을 누르면 윈도우 기본 '창 끌기'로 이동(화면 끝 붙이기 포함),
//    두 번 누르면(더블클릭) 최대화 ↔ 원래 크기
//
// C# 5(.NET Framework 4 기본 csc)로 컴파일되도록 최신 문법은 쓰지 않는다.

using System;
using System.Drawing;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace OTAlarmNative
{
    public class FrameHelper : NativeWindow
    {
        const int WM_NCCALCSIZE = 0x0083, WM_GETMINMAXINFO = 0x0024, WM_STYLECHANGING = 0x007C;
        const int WM_NCLBUTTONDOWN = 0x00A1, HTCAPTION = 2, GWL_STYLE = -16;
        const int WM_SYSCOMMAND = 0x0112, SC_MAXIMIZE = 0xF030, SC_RESTORE = 0xF120;
        const int WS_CAPTION = 0x00C00000, WS_THICKFRAME = 0x00040000, WS_SYSMENU = 0x00080000;
        const int WS_MINIMIZEBOX = 0x00020000, WS_MAXIMIZEBOX = 0x00010000;
        const int WANT = WS_CAPTION | WS_THICKFRAME | WS_SYSMENU | WS_MINIMIZEBOX | WS_MAXIMIZEBOX;
        const uint SWP_NOSIZE = 0x1, SWP_NOMOVE = 0x2, SWP_NOZORDER = 0x4, SWP_NOACTIVATE = 0x10, SWP_FRAMECHANGED = 0x20;

        [StructLayout(LayoutKind.Sequential)] public struct RECT { public int left, top, right, bottom; }
        [StructLayout(LayoutKind.Sequential)] public struct POINT { public int x, y; }
        [StructLayout(LayoutKind.Sequential)] public struct MINMAXINFO { public POINT reserved, maxSize, maxPosition, minTrackSize, maxTrackSize; }
        [StructLayout(LayoutKind.Sequential)] public struct STYLESTRUCT { public int oldStyle, newStyle; }

        [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr h);
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
        [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref POINT p);
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
        [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
        [DllImport("user32.dll", EntryPoint = "GetDpiForWindow")] static extern uint GetDpiForWindowNative(IntPtr h);
        [DllImport("user32.dll", EntryPoint = "GetSystemMetricsForDpi")] static extern int GetSystemMetricsForDpiNative(int i, uint dpi);

        readonly Form form;
        readonly int minW, minH;   // 최소 '보이는 창' 크기(논리 px, 100% 배율 기준)

        public FrameHelper(Form f, int minWidth, int minHeight)
        {
            form = f;
            minW = minWidth;
            minH = minHeight;
            AssignHandle(f.Handle);
            SetWindowLong(Handle, GWL_STYLE, GetWindowLong(Handle, GWL_STYLE) | WANT);
            SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0,
                SWP_NOSIZE | SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED);
        }

        public int Dpi()
        {
            try { uint d = GetDpiForWindowNative(Handle); if (d > 0) return (int)d; }
            catch (Exception) { }
            return 96;
        }

        // 좌·우·아래에 남기는 (보이지 않는) 크기 조절 틀 두께 — 물리 px
        public int Frame()
        {
            int dpi = Dpi();
            try { return GetSystemMetricsForDpiNative(32, (uint)dpi) + GetSystemMetricsForDpiNative(92, (uint)dpi); }
            catch (Exception) { return GetSystemMetrics(32) + GetSystemMetrics(92); }   // SM_CXFRAME + SM_CXPADDEDBORDER
        }

        // 최소 창 크기(틀 포함, 물리 px) — WM_GETMINMAXINFO 에 쓰고, 셀프테스트에서도 확인
        public int[] MinTrack()
        {
            double s = Dpi() / 96.0;
            int fr = Frame();
            return new int[] { (int)Math.Round(minW * s) + 2 * fr, (int)Math.Round(minH * s) + fr };
        }

        // 보이는 창(=화면 영역) 크기를 물리 px 로 맞춤. center=true 면 작업 영역 가운데로.
        public void SetClientSize(int w, int h, bool center)
        {
            RECT wr, cr;
            GetWindowRect(Handle, out wr);
            GetClientRect(Handle, out cr);
            POINT o = new POINT();
            ClientToScreen(Handle, ref o);
            int left = o.x - wr.left, top = o.y - wr.top;                 // 왼쪽 틀, 위쪽 틀(0)
            int fw = (wr.right - wr.left) - (cr.right - cr.left);         // 좌+우 틀
            int fh = (wr.bottom - wr.top) - (cr.bottom - cr.top);         // 위+아래 틀
            int x = wr.left, y = wr.top;
            if (center)
            {
                Rectangle wa = Screen.FromHandle(Handle).WorkingArea;
                x = wa.Left + (wa.Width - w) / 2 - left;
                y = Math.Max(wa.Top, wa.Top + (wa.Height - h) / 2) - top;
            }
            SetWindowPos(Handle, IntPtr.Zero, x, y, w + fw, h + fh, SWP_NOZORDER | SWP_NOACTIVATE);
        }

        int lastDownTick;
        Point lastDownPos;

        // HTML 맨 윗줄을 눌렀을 때: 윈도우 기본 창 끌기 시작(마우스를 이미 뗐으면 무시).
        // 윈도우 더블클릭 간격·범위 안에서 두 번 누르면 최대화 ↔ 원래 크기(보통 제목줄과 같음).
        public void BeginDrag()
        {
            Point down = Cursor.Position;
            int tick = Environment.TickCount;
            Size dz = SystemInformation.DoubleClickSize;
            bool dbl = lastDownTick != 0
                && unchecked(tick - lastDownTick) <= SystemInformation.DoubleClickTime
                && Math.Abs(down.X - lastDownPos.X) <= dz.Width
                && Math.Abs(down.Y - lastDownPos.Y) <= dz.Height;
            lastDownTick = dbl ? 0 : tick;
            lastDownPos = down;
            form.BeginInvoke((MethodInvoker)delegate
            {
                if (dbl)
                {
                    SendMessage(Handle, WM_SYSCOMMAND, (IntPtr)(IsZoomed(Handle) ? SC_RESTORE : SC_MAXIMIZE), IntPtr.Zero);
                    return;
                }
                if ((Control.MouseButtons & MouseButtons.Left) == 0) return;
                Point p = Cursor.Position;
                int lp = ((p.Y & 0xFFFF) << 16) | (p.X & 0xFFFF);
                ReleaseCapture();
                SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)HTCAPTION, (IntPtr)lp);
            });
        }

        // 가운데 버튼: 최대화 ↔ 원래 크기(윈도우 기본 명령이라 애니메이션 포함)
        public void ToggleMaximize()
        {
            form.BeginInvoke((MethodInvoker)delegate
            {
                SendMessage(Handle, WM_SYSCOMMAND, (IntPtr)(IsZoomed(Handle) ? SC_RESTORE : SC_MAXIMIZE), IntPtr.Zero);
            });
        }

        // HTML 위쪽 가장자리·위 모서리를 눌렀을 때: 윈도우 기본 크기 조절 시작
        // edge: "top" | "topleft" | "topright"
        public void BeginResize(string edge)
        {
            int ht = edge == "topleft" ? 13 : edge == "topright" ? 14 : 12;   // HTTOPLEFT / HTTOPRIGHT / HTTOP
            form.BeginInvoke((MethodInvoker)delegate
            {
                if ((Control.MouseButtons & MouseButtons.Left) == 0 || IsZoomed(Handle)) return;
                Point p = Cursor.Position;
                int lp = ((p.Y & 0xFFFF) << 16) | (p.X & 0xFFFF);
                ReleaseCapture();
                SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)ht, (IntPtr)lp);
            });
        }

        protected override void WndProc(ref Message m)
        {
            if (m.Msg == WM_NCCALCSIZE && m.WParam != IntPtr.Zero)
            {
                // 기본 계산(좌·우·아래 틀 유지) 후 위쪽 제목줄만 없앰. 최대화 땐 화면 밖으로 나간 틀만큼 내림.
                RECT before = (RECT)Marshal.PtrToStructure(m.LParam, typeof(RECT));
                base.WndProc(ref m);
                RECT after = (RECT)Marshal.PtrToStructure(m.LParam, typeof(RECT));
                after.top = before.top + (IsZoomed(Handle) ? (after.left - before.left) : 0);
                Marshal.StructureToPtr(after, m.LParam, false);
                m.Result = IntPtr.Zero;
                return;
            }
            if (m.Msg == WM_GETMINMAXINFO)
            {
                base.WndProc(ref m);
                MINMAXINFO mm = (MINMAXINFO)Marshal.PtrToStructure(m.LParam, typeof(MINMAXINFO));
                int[] mt = MinTrack();
                mm.minTrackSize.x = mt[0];
                mm.minTrackSize.y = mt[1];
                Marshal.StructureToPtr(mm, m.LParam, false);
                m.Result = IntPtr.Zero;
                return;
            }
            if (m.Msg == WM_STYLECHANGING && (int)m.WParam.ToInt64() == GWL_STYLE)
            {
                // WinForms 가 스타일을 다시 쓰더라도 제목줄·크기조절 스타일은 유지
                STYLESTRUCT ss = (STYLESTRUCT)Marshal.PtrToStructure(m.LParam, typeof(STYLESTRUCT));
                ss.newStyle |= WANT;
                Marshal.StructureToPtr(ss, m.LParam, false);
            }
            base.WndProc(ref m);
        }
    }
}
