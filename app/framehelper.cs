// 곁두리 데스크 — 제목줄을 직접 그리는(frameless) 창을 '보통 창'처럼 동작하게 하는 도우미.
//
// 파이썬이 아니라 C#(.NET) 코드로 창 메시지를 처리하므로 화면(UI) 스레드에서 파이썬이
// 돌지 않는다(예전 멈춤 원인 회피). 빌드 때 csc 로 framehelper.dll 로 컴파일해 exe 에 넣는다.
//
//  - 윈도우 제목줄은 없앰(WM_NCCALCSIZE 에서 위쪽 틀 0) — 맨 윗줄은 HTML 이 그림
//  - 좌·우·아래에는 보이지 않는 크기 조절 틀을 남김 → 가장자리를 끌어 크기 조절
//    위쪽·위 모서리는 HTML 손잡이(.rz) → BeginResize() 로 같은 기본 크기 조절
//  - 최소 크기 제한(WM_GETMINMAXINFO), 최대화·Win+방향키 창 붙이기, 최소화 애니메이션
//  - BeginDrag(): HTML 맨 윗줄을 끌면 윈도우 기본 '창 끌기'로 이동(화면 끝 붙이기 포함)
//  - ToggleMaximize(): 최대화 버튼·맨 윗줄 더블클릭 → 최대화 ↔ 원래 크기
//  - 최소화·최대화 후 원래 크기로 돌아올 때 크기 유지(아래 KeepSizeOnRestore 설명)
//  - StartHangWatch(): 창이 응답하지 않으면 그때 UI 스레드가 어디서 막혔는지 파일로 남김
//    (파이썬과 무관한 .NET 스레드라 파이썬 전체가 멈춰도 기록됨)
//
// C# 5(.NET Framework 4 기본 csc)로 컴파일되도록 최신 문법은 쓰지 않는다.

using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Text;
using System.Threading;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace OTAlarmNative
{
    public class FrameHelper : NativeWindow
    {
        const int WM_WINDOWPOSCHANGING = 0x0046, WM_WINDOWPOSCHANGED = 0x0047;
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
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h, int i);
        [DllImport("user32.dll")] static extern int SetWindowLong(IntPtr h, int i, int v);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int cx, int cy, uint flags);
        [DllImport("user32.dll")] static extern bool GetWindowRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h, out RECT r);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h, ref POINT p);
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h, int msg, IntPtr w, IntPtr l);
        [DllImport("user32.dll")] static extern IntPtr SendMessageTimeout(IntPtr h, int msg, IntPtr w, IntPtr l, int flags, int timeout, out IntPtr result);
        [DllImport("user32.dll")] static extern bool IsWindow(IntPtr h);
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);
        [DllImport("user32.dll")] static extern void keybd_event(byte vk, byte scan, uint flags, UIntPtr extra);
        [DllImport("dwmapi.dll")] static extern int DwmGetWindowAttribute(IntPtr h, int attr, out RECT r, int size);
        [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
        [DllImport("user32.dll", EntryPoint = "GetDpiForWindow")] static extern uint GetDpiForWindowNative(IntPtr h);
        [DllImport("user32.dll", EntryPoint = "GetSystemMetricsForDpi")] static extern int GetSystemMetricsForDpiNative(int i, uint dpi);

        readonly Form form;
        readonly Thread uiThread;   // 이 도우미를 만든(창을 가진) 스레드
        readonly int minW, minH;   // 가로: 이보다는 절대 안 줄어듦 / 세로: 최소 높이(화면이 더 낮으면 화면 높이) — 논리 px

        // 최소화(또는 최대화)했다가 원래 크기로 돌아올 때 WinForms 가 '최소화 전 안쪽 크기'로 창 크기를
        // 다시 맞추는데, 틀 없는 창(FormBorderStyle.None) 기준으로 계산해 우리가 남겨 둔 좌·우·아래
        // 크기 조절 틀만큼(100% 배율에서 가로 16px·세로 8px) 매번 창이 줄어든다.
        // 윈도우가 이미 정확한 크기로 되돌려 놓았으므로, 그 직후 WinForms 의 크기 변경은 막는다.
        public bool KeepSizeOnRestore = true;
        bool wasMinOrMax;   // 직전 상태가 최소화/최대화였는지
        bool keepSize;      // 원래 크기로 돌아온 직후 WinForms 처리 중

        public FrameHelper(Form f, int minWidth, int minHeight)
        {
            form = f;
            uiThread = Thread.CurrentThread;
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
            int fr = Frame();
            int[] c = MinClient();
            return new int[] { c[0] + 2 * fr, c[1] + fr };
        }

        // 최소 '보이는 창' 크기(물리 px). 가로 = 창이 놓인 모니터 작업 영역의 절반
        // (Win+← 로 왼쪽에 붙였을 때 '보이는 창' 폭과 정확히 같게). 큰 모니터는 960 까지,
        // 단 minW 보다는 작아지지 않음.
        // 세로 = minH, 단 작업 영역이 더 낮으면 작업 영역 높이.
        public const int BigScreenMinW = 960;   // 화면 절반이 이보다 넓은 큰 모니터에서도 이 폭까지는 줄일 수 있음(논리 px)
        // 윈도우 창 붙이기는 '눈에 보이는 창 테두리'(DWM 확장 틀) 기준으로 화면 절반에 맞춘다.
        // 보이는 테두리 중 화면(안쪽) 밖 부분 = 확장 틀 폭 - 안쪽 폭(물리 px). Windows 11 은 보통 0.
        public int VisibleBorder()
        {
            try
            {
                RECT eb, cr, wr;
                GetClientRect(Handle, out cr);
                GetWindowRect(Handle, out wr);
                if (IsIconic(Handle)) return 0;
                if (DwmGetWindowAttribute(Handle, 9, out eb, Marshal.SizeOf(typeof(RECT))) == 0)   // DWMWA_EXTENDED_FRAME_BOUNDS
                {
                    int v = (eb.right - eb.left) - (cr.right - cr.left);
                    if (v >= 0 && v <= (wr.right - wr.left) - (cr.right - cr.left)) return v;
                }
            }
            catch (Exception) { }
            return 0;
        }

        // 맨 윗줄 ≪ / ≫ 버튼: 어떤 상태(최대화·반대쪽에 붙음·보통)에서 눌러도 무조건 왼쪽/오른쪽 절반으로.
        // dir < 0 왼쪽, > 0 오른쪽.
        //  1) 최대화면 먼저 원래 크기로(Win+← 를 최대화 창에 보내면 '가운데'로만 돌아오기 때문)
        //  2) 이미 그쪽 절반이면 끝
        //  3) 다른 곳에 붙어 있으면(화면 위아래를 꽉 채움) 직접 절반 자리로 옮김
        //  4) 보통 창이면 윈도우 기본 창 붙이기(Win+←/→)를 보내고, 0.4초 뒤에도 절반이 아니면 직접 옮김
        //     (윈도우 '창 맞춤' 설정이 꺼져 있어도 절반으로 가게)
        public void Snap(int dir)
        {
            form.BeginInvoke((MethodInvoker)delegate
            {
                if (IsIconic(Handle)) SendMessage(Handle, WM_SYSCOMMAND, (IntPtr)SC_RESTORE, IntPtr.Zero);
                if (IsZoomed(Handle)) SendMessage(Handle, WM_SYSCOMMAND, (IntPtr)SC_RESTORE, IntPtr.Zero);
                SetForegroundWindow(Handle);
                if (AtHalf(dir)) return;
                if (Arranged()) { MoveToHalf(dir); return; }
                const byte VK_LWIN = 0x5B, VK_LEFT = 0x25, VK_RIGHT = 0x27;
                const uint EXT = 0x1, UP = 0x2;
                byte arrow = dir < 0 ? VK_LEFT : VK_RIGHT;
                keybd_event(VK_LWIN, 0, EXT, UIntPtr.Zero);
                keybd_event(arrow, 0, EXT, UIntPtr.Zero);
                keybd_event(arrow, 0, EXT | UP, UIntPtr.Zero);
                keybd_event(VK_LWIN, 0, EXT | UP, UIntPtr.Zero);
                System.Windows.Forms.Timer t = new System.Windows.Forms.Timer();
                t.Interval = 400;
                t.Tick += delegate
                {
                    t.Stop(); t.Dispose();
                    if (!IsWindow(Handle) || IsIconic(Handle)) return;
                    if (IsZoomed(Handle)) SendMessage(Handle, WM_SYSCOMMAND, (IntPtr)SC_RESTORE, IntPtr.Zero);
                    if (!AtHalf(dir)) MoveToHalf(dir);
                };
                t.Start();
            });
        }

        // 눈에 보이는 창 테두리(DWM 확장 틀, 물리 px). 못 구하면 창 틀에서 좌·우·아래 크기 조절 틀을 뺀 값
        RECT Visible()
        {
            RECT eb, wr;
            GetWindowRect(Handle, out wr);
            if (DwmGetWindowAttribute(Handle, 9, out eb, Marshal.SizeOf(typeof(RECT))) == 0 && eb.right > eb.left) return eb;
            int fr = Frame();
            eb.left = wr.left + fr; eb.right = wr.right - fr; eb.top = wr.top; eb.bottom = wr.bottom - fr;
            return eb;
        }

        RECT HalfRect(int dir)
        {
            Rectangle wa = Screen.FromHandle(Handle).WorkingArea;
            int mid = wa.Left + wa.Width / 2;
            RECT r;
            r.top = wa.Top; r.bottom = wa.Bottom;
            r.left = dir < 0 ? wa.Left : mid;
            r.right = dir < 0 ? mid : wa.Right;
            return r;
        }

        static bool Near(int a, int b) { return Math.Abs(a - b) <= 2; }

        public bool AtHalf(int dir)
        {
            RECT v = Visible(), h = HalfRect(dir);
            return Near(v.left, h.left) && Near(v.right, h.right) && Near(v.top, h.top) && Near(v.bottom, h.bottom);
        }

        // 그쪽 끝(왼쪽 끝/오른쪽 끝)에 위아래 꽉 차게 붙어 있는지(셀프테스트용, 아주 작은 화면 포함)
        public bool AtSide(int dir)
        {
            Rectangle wa = Screen.FromHandle(Handle).WorkingArea;
            RECT v = Visible();
            bool edge = dir < 0 ? Near(v.left, wa.Left) : Near(v.right, wa.Right);
            return edge && Near(v.top, wa.Top) && Near(v.bottom, wa.Bottom);
        }

        // 화면 위아래를 꽉 채운 상태 = 어딘가(왼쪽·오른쪽 등)에 붙어 있음
        bool Arranged()
        {
            Rectangle wa = Screen.FromHandle(Handle).WorkingArea;
            RECT v = Visible();
            return Near(v.top, wa.Top) && Near(v.bottom, wa.Bottom);
        }

        // 보이는 테두리가 화면(작업 영역) 왼쪽/오른쪽 절반과 정확히 겹치게 직접 옮김
        public void MoveToHalf(int dir)
        {
            if (IsZoomed(Handle)) SendMessage(Handle, WM_SYSCOMMAND, (IntPtr)SC_RESTORE, IntPtr.Zero);
            RECT wr, v = Visible(), h = HalfRect(dir);
            GetWindowRect(Handle, out wr);
            int dl = v.left - wr.left, dt = v.top - wr.top, dr = wr.right - v.right, db = wr.bottom - v.bottom;
            int x = h.left - dl, y = h.top - dt;
            int w = (h.right - h.left) + dl + dr, hh = (h.bottom - h.top) + dt + db;
            int[] mt = MinTrack();
            if (w < mt[0]) { if (dir > 0) x -= mt[0] - w; w = mt[0]; }   // 화면 절반이 최소 폭보다 좁은 아주 작은 화면: 그쪽 끝에 맞춤
            SetWindowPos(Handle, IntPtr.Zero, x, y, w, hh, SWP_NOZORDER | SWP_NOACTIVATE);
        }

        public int[] MinClient()
        {
            double s = Dpi() / 96.0;
            Rectangle wa = Screen.FromHandle(Handle).WorkingArea;
            int w = Math.Min(wa.Width / 2 - VisibleBorder(), (int)Math.Round(BigScreenMinW * s));   // 큰 모니터는 960까지
            w = Math.Max(w, (int)Math.Round(minW * s));
            int h = Math.Min((int)Math.Round(minH * s), wa.Height);
            return new int[] { w, h };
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

        // HTML 맨 윗줄을 누른 채 움직였을 때: 윈도우 기본 창 끌기 시작(마우스를 이미 뗐으면 무시).
        // (더블클릭 최대화는 HTML dblclick → ToggleMaximize)
        public void BeginDrag()
        {
            form.BeginInvoke((MethodInvoker)delegate
            {
                if ((Control.MouseButtons & MouseButtons.Left) == 0) return;
                Point p = Cursor.Position;
                int lp = ((p.Y & 0xFFFF) << 16) | (p.X & 0xFFFF);
                ReleaseCapture();
                SendMessage(Handle, WM_NCLBUTTONDOWN, (IntPtr)HTCAPTION, (IntPtr)lp);
            });
        }

        // 파일 찾기: 목록 줄을 끌어 탐색기·바탕 화면·다른 프로그램에 놓기(탐색기에서 끄는 것과 같음:
        // 같은 드라이브면 옮기기, 다른 드라이브면 복사, Ctrl=복사 · Shift=옮기기 · Alt=바로 가기)
        public void DragFiles(string[] paths)
        {
            form.BeginInvoke((MethodInvoker)delegate
            {
                if ((Control.MouseButtons & MouseButtons.Left) == 0 || paths == null || paths.Length == 0) return;
                try
                {
                    DataObject data = new DataObject(DataFormats.FileDrop, paths);
                    form.DoDragDrop(data, DragDropEffects.Copy | DragDropEffects.Move | DragDropEffects.Link);
                }
                catch (Exception) { }
            });
        }

        // 파일 찾기: 윈도우 탐색기 오른쪽 클릭 메뉴(연결 프로그램·보내기·압축·속성 …)를 마우스 자리에 띄움
        public void ShellMenu(string[] paths)
        {
            form.BeginInvoke((MethodInvoker)delegate
            {
                try { FileShell.ShowMenu(Handle, paths, Cursor.Position); }
                catch (Exception) { }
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

        // ---------------- 멈춤 기록(.NET 스레드) ----------------
        // 1초마다 창에 빈 메시지를 보내 2초 안에 처리하는지 본다. 응답하지 않으면 시각과 함께
        // 그 순간 UI 스레드의 호출 위치(스택)를 path 에 남긴다. 다시 응답하면 멈춘 시간을 남긴다.
        public void StartHangWatch(string path)
        {
            IntPtr h = Handle;
            Thread ui = uiThread;
            Thread t = new Thread(delegate () { WatchLoop(path, h, ui); });
            t.IsBackground = true;
            t.Name = "hang-watch-native";
            t.Start();
        }

        static void WatchLoop(string path, IntPtr h, Thread ui)
        {
            DateTime since = DateTime.MinValue;
            int dumps = 0;
            while (true)
            {
                Thread.Sleep(1000);
                try
                {
                    if (!IsWindow(h)) continue;
                    DateTime t0 = DateTime.Now;
                    IntPtr res;
                    IntPtr ok = SendMessageTimeout(h, 0, IntPtr.Zero, IntPtr.Zero, 0x0002, 2000, out res);  // WM_NULL, SMTO_ABORTIFHUNG
                    if (ok != IntPtr.Zero)
                    {
                        if (since != DateTime.MinValue)
                        {
                            Append(path, string.Format("----- [C#] 다시 응답함: 약 {0:0.0}초 멈춤\r\n\r\n", (DateTime.Now - since).TotalSeconds));
                            since = DateTime.MinValue;
                        }
                        continue;
                    }
                    if (since == DateTime.MinValue) { since = t0; dumps = 0; }
                    if (dumps >= 3) continue;
                    dumps++;
                    StringBuilder sb = new StringBuilder();
                    sb.AppendFormat("===== {0:yyyy-MM-dd HH:mm:ss} [C#] 창이 응답하지 않음 ({1:0}초째)\r\n",
                        DateTime.Now, (DateTime.Now - since).TotalSeconds);
                    if (dumps == 1) sb.Append(UiStack(ui));
                    Append(path, sb.ToString());
                }
                catch (Exception e)
                {
                    Append(path, "[C#] 감시 오류: " + e.GetType().Name + " " + e.Message + "\r\n");
                }
            }
        }

        // UI 스레드를 잠깐 멈추고 호출 위치를 읽는다(.NET Framework 전용 기능 — 진단용, 멈췄을 때 한 번만)
        static string UiStack(Thread ui)
        {
            StringBuilder sb = new StringBuilder("--- UI 스레드 호출 위치(.NET)\r\n");
            try
            {
#pragma warning disable 618
                StackTrace st = null;
                ui.Suspend();
                try { st = new StackTrace(ui, false); }
                finally { ui.Resume(); }
#pragma warning restore 618
                for (int i = 0; i < st.FrameCount && i < 40; i++)
                {
                    System.Reflection.MethodBase mb = st.GetFrame(i).GetMethod();
                    if (mb == null) continue;
                    sb.Append("  at ").Append(mb.DeclaringType != null ? mb.DeclaringType.FullName : "?")
                      .Append(".").Append(mb.Name).Append("\r\n");
                }
            }
            catch (Exception e)
            {
                sb.Append("  (읽지 못함: ").Append(e.GetType().Name).Append(" ").Append(e.Message).Append(")\r\n");
            }
            return sb.ToString();
        }

        static readonly object fileLock = new object();
        static void Append(string path, string text)
        {
            try
            {
                lock (fileLock)
                {
                    FileInfo fi = new FileInfo(path);
                    if (fi.Exists && fi.Length > 512 * 1024)
                    {
                        string old = path + ".1";
                        if (File.Exists(old)) File.Delete(old);
                        File.Move(path, old);
                    }
                    File.AppendAllText(path, text, new UTF8Encoding(false));
                }
            }
            catch (Exception) { }
        }

        protected override void WndProc(ref Message m)
        {
            if (FileShell.MenuMsg(ref m)) return;
            if (m.Msg == WM_WINDOWPOSCHANGED)
            {
                bool normal = !IsIconic(Handle) && !IsZoomed(Handle);
                bool restored = normal && wasMinOrMax;
                wasMinOrMax = !normal;
                if (restored && KeepSizeOnRestore)
                {
                    keepSize = true;
                    try { base.WndProc(ref m); }
                    finally { keepSize = false; }
                    return;
                }
            }
            if (m.Msg == WM_WINDOWPOSCHANGING && keepSize)
            {
                // WINDOWPOS { hwnd, hwndInsertAfter, x, y, cx, cy, flags } — 크기는 그대로, 위치 변경만 허용
                int off = IntPtr.Size * 2 + 16;
                Marshal.WriteInt32(m.LParam, off, Marshal.ReadInt32(m.LParam, off) | (int)SWP_NOSIZE);
            }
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

    // ---------------- 파일 찾기: 실제 아이콘 · 탐색기 메뉴 ----------------
    public static class FileShell
    {
        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        struct SHFILEINFO
        {
            public IntPtr hIcon; public int iIcon; public uint dwAttributes;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string szDisplayName;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 80)] public string szTypeName;
        }
        [StructLayout(LayoutKind.Sequential)]
        struct CMINVOKECOMMANDINFO
        {
            public int cbSize; public int fMask; public IntPtr hwnd; public IntPtr lpVerb;
            public IntPtr lpParameters; public IntPtr lpDirectory; public int nShow; public int dwHotKey; public IntPtr hIcon;
        }
        [ComImport, Guid("000214E6-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IShellFolder
        {
            [PreserveSig] int ParseDisplayName(IntPtr hwnd, IntPtr pbc, [MarshalAs(UnmanagedType.LPWStr)] string name, IntPtr eaten, out IntPtr pidl, IntPtr attrs);
            [PreserveSig] int EnumObjects(IntPtr hwnd, int flags, out IntPtr ppenum);
            [PreserveSig] int BindToObject(IntPtr pidl, IntPtr pbc, ref Guid riid, out IntPtr ppv);
            [PreserveSig] int BindToStorage(IntPtr pidl, IntPtr pbc, ref Guid riid, out IntPtr ppv);
            [PreserveSig] int CompareIDs(IntPtr lParam, IntPtr pidl1, IntPtr pidl2);
            [PreserveSig] int CreateViewObject(IntPtr hwnd, ref Guid riid, out IntPtr ppv);
            [PreserveSig] int GetAttributesOf(uint cidl, IntPtr apidl, ref uint rgfInOut);
            [PreserveSig] int GetUIObjectOf(IntPtr hwnd, uint cidl, [MarshalAs(UnmanagedType.LPArray)] IntPtr[] apidl, ref Guid riid, IntPtr rgfReserved, out IntPtr ppv);
        }
        // IContextMenu3 (IContextMenu · IContextMenu2 의 메서드를 순서대로 포함)
        [ComImport, Guid("BCFCE0A0-EC17-11D0-8D10-00A0C90F2719"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IContextMenu3
        {
            [PreserveSig] int QueryContextMenu(IntPtr hmenu, uint index, uint idFirst, uint idLast, uint flags);
            [PreserveSig] int InvokeCommand(ref CMINVOKECOMMANDINFO info);
            [PreserveSig] int GetCommandString(UIntPtr idCmd, uint type, IntPtr reserved, IntPtr name, uint cch);
            [PreserveSig] int HandleMenuMsg(int msg, IntPtr w, IntPtr l);
            [PreserveSig] int HandleMenuMsg2(int msg, IntPtr w, IntPtr l, out IntPtr result);
        }
        [ComImport, Guid("000214E4-0000-0000-C000-000000000046"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IContextMenu
        {
            [PreserveSig] int QueryContextMenu(IntPtr hmenu, uint index, uint idFirst, uint idLast, uint flags);
            [PreserveSig] int InvokeCommand(ref CMINVOKECOMMANDINFO info);
        }

        [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern IntPtr SHGetFileInfo(string path, uint attr, ref SHFILEINFO info, uint size, uint flags);
        [DllImport("shell32.dll", CharSet = CharSet.Unicode)] static extern int SHParseDisplayName(string name, IntPtr bc, out IntPtr pidl, uint sfgaoIn, out uint sfgaoOut);
        [DllImport("shell32.dll")] static extern int SHBindToParent(IntPtr pidl, ref Guid riid, out IntPtr ppv, out IntPtr ppidlLast);
        [DllImport("shell32.dll")] static extern void ILFree(IntPtr pidl);
        [DllImport("user32.dll")] static extern bool DestroyIcon(IntPtr h);
        [DllImport("user32.dll")] static extern IntPtr CreatePopupMenu();
        [DllImport("user32.dll")] static extern bool DestroyMenu(IntPtr h);
        [DllImport("user32.dll")] static extern int TrackPopupMenuEx(IntPtr hmenu, uint flags, int x, int y, IntPtr hwnd, IntPtr tpm);
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr h);

        const uint SHGFI_ICON = 0x100, SHGFI_SMALLICON = 0x1, SHGFI_USEFILEATTRIBUTES = 0x10;
        const uint FILE_ATTRIBUTE_DIRECTORY = 0x10, FILE_ATTRIBUTE_NORMAL = 0x80;
        const int WM_INITMENUPOPUP = 0x117, WM_DRAWITEM = 0x2B, WM_MEASUREITEM = 0x2C, WM_MENUCHAR = 0x120, WM_MENUSELECT = 0x11F;

        static IContextMenu3 active;   // 탐색기 메뉴가 떠 있는 동안만

        // 아이콘을 PNG(base64)로. spec: "f" = 폴더, "e.hwp" = 그 확장자(디스크 안 읽음), "pC:\\…\\a.exe" = 그 파일 자체의 아이콘
        // 셸 함수는 STA 스레드에서 불러야 해서 따로 스레드를 띄워 처리(5초 넘으면 있는 것만)
        public static string[] Icons(string[] specs, bool small)
        {
            string[] result = new string[specs == null ? 0 : specs.Length];
            if (result.Length == 0) return result;
            Thread t = new Thread(delegate ()
            {
                for (int i = 0; i < specs.Length; i++)
                {
                    try { result[i] = One(specs[i], small); }
                    catch (Exception) { result[i] = ""; }
                }
            });
            t.SetApartmentState(ApartmentState.STA);
            t.IsBackground = true;
            t.Start();
            t.Join(5000);
            for (int i = 0; i < result.Length; i++) if (result[i] == null) result[i] = "";
            return result;
        }

        static string One(string spec, bool small)
        {
            if (string.IsNullOrEmpty(spec)) return "";
            SHFILEINFO fi = new SHFILEINFO();
            uint flags = SHGFI_ICON | (small ? SHGFI_SMALLICON : 0u);
            uint attr = 0;
            string p;
            char kind = spec[0];
            string rest = spec.Substring(1);
            if (kind == 'p') p = rest;
            else
            {
                flags |= SHGFI_USEFILEATTRIBUTES;
                if (kind == 'f') { p = "folder"; attr = FILE_ATTRIBUTE_DIRECTORY; }
                else { p = "file" + rest; attr = FILE_ATTRIBUTE_NORMAL; }
            }
            IntPtr r = SHGetFileInfo(p, attr, ref fi, (uint)Marshal.SizeOf(typeof(SHFILEINFO)), flags);
            if (r == IntPtr.Zero || fi.hIcon == IntPtr.Zero) return "";
            try
            {
                using (Icon ic = Icon.FromHandle(fi.hIcon))
                using (Bitmap bmp = ic.ToBitmap())
                using (MemoryStream ms = new MemoryStream())
                {
                    bmp.Save(ms, System.Drawing.Imaging.ImageFormat.Png);
                    return Convert.ToBase64String(ms.ToArray());
                }
            }
            finally { DestroyIcon(fi.hIcon); }
        }

        // 탐색기 오른쪽 클릭 메뉴. 같은 폴더 안의 것만 한꺼번에(다르면 첫 번째 폴더의 것만). UI 스레드에서 부름
        public static void ShowMenu(IntPtr hwnd, string[] paths, Point pt)
        {
            if (paths == null || paths.Length == 0) return;
            IntPtr[] full = new IntPtr[paths.Length];
            IntPtr parentPtr = IntPtr.Zero, cmPtr = IntPtr.Zero, hmenu = IntPtr.Zero;
            IShellFolder parent = null;
            object cmObj = null;
            try
            {
                string dir0 = null;
                System.Collections.Generic.List<IntPtr> last = new System.Collections.Generic.List<IntPtr>();
                Guid iidSf = typeof(IShellFolder).GUID;
                for (int i = 0; i < paths.Length; i++)
                {
                    string dir = Path.GetDirectoryName(paths[i]);
                    if (dir0 != null && !string.Equals(dir, dir0, StringComparison.OrdinalIgnoreCase)) continue;
                    uint outAttr;
                    if (SHParseDisplayName(paths[i], IntPtr.Zero, out full[i], 0, out outAttr) != 0 || full[i] == IntPtr.Zero) continue;
                    IntPtr ppv, child;
                    if (SHBindToParent(full[i], ref iidSf, out ppv, out child) != 0) continue;
                    if (dir0 == null) { dir0 = dir; parentPtr = ppv; parent = (IShellFolder)Marshal.GetObjectForIUnknown(ppv); }
                    else Marshal.Release(ppv);
                    last.Add(child);
                }
                if (parent == null || last.Count == 0) return;
                Guid iidCm = typeof(IContextMenu).GUID;
                if (parent.GetUIObjectOf(hwnd, (uint)last.Count, last.ToArray(), ref iidCm, IntPtr.Zero, out cmPtr) != 0 || cmPtr == IntPtr.Zero) return;
                cmObj = Marshal.GetObjectForIUnknown(cmPtr);
                IContextMenu cm = (IContextMenu)cmObj;
                active = cmObj as IContextMenu3;
                hmenu = CreatePopupMenu();
                uint cmf = 0x0;                                   // CMF_NORMAL
                if ((Control.ModifierKeys & Keys.Shift) != 0) cmf |= 0x100;   // CMF_EXTENDEDVERBS(Shift = 더 많은 항목)
                cm.QueryContextMenu(hmenu, 0, 1, 0x7FFF, cmf);
                SetForegroundWindow(hwnd);
                int cmd = TrackPopupMenuEx(hmenu, 0x100 | 0x2, pt.X, pt.Y, hwnd, IntPtr.Zero);   // TPM_RETURNCMD | TPM_RIGHTBUTTON
                active = null;
                if (cmd > 0)
                {
                    CMINVOKECOMMANDINFO ci = new CMINVOKECOMMANDINFO();
                    ci.cbSize = Marshal.SizeOf(typeof(CMINVOKECOMMANDINFO));
                    ci.hwnd = hwnd;
                    ci.lpVerb = (IntPtr)(cmd - 1);
                    ci.nShow = 1;                                  // SW_SHOWNORMAL
                    cm.InvokeCommand(ref ci);
                }
            }
            finally
            {
                active = null;
                if (hmenu != IntPtr.Zero) DestroyMenu(hmenu);
                if (cmObj != null) Marshal.ReleaseComObject(cmObj);
                if (cmPtr != IntPtr.Zero) Marshal.Release(cmPtr);
                if (parent != null) Marshal.ReleaseComObject(parent);
                if (parentPtr != IntPtr.Zero) Marshal.Release(parentPtr);
                for (int i = 0; i < full.Length; i++) if (full[i] != IntPtr.Zero) ILFree(full[i]);
            }
        }

        // 메뉴가 떠 있는 동안 '보내기'·'연결 프로그램' 같은 하위 메뉴를 채우는 메시지를 넘겨줌
        public static bool MenuMsg(ref Message m)
        {
            IContextMenu3 cm = active;
            if (cm == null) return false;
            if (m.Msg != WM_INITMENUPOPUP && m.Msg != WM_DRAWITEM && m.Msg != WM_MEASUREITEM && m.Msg != WM_MENUCHAR && m.Msg != WM_MENUSELECT) return false;
            try
            {
                IntPtr res;
                if (cm.HandleMenuMsg2(m.Msg, m.WParam, m.LParam, out res) == 0)
                {
                    m.Result = m.Msg == WM_INITMENUPOPUP ? IntPtr.Zero : res;
                    return m.Msg != WM_MENUSELECT;
                }
            }
            catch (Exception) { }
            return false;
        }
    }
}
