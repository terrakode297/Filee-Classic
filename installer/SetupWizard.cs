using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("Filee Classic Setup")]
[assembly: AssemblyDescription("Installer resmi Filee Classic — Offline File Converter & Donut Menu")]
[assembly: AssemblyCompany("Filee Classic")]
[assembly: AssemblyProduct("Filee Classic")]
[assembly: AssemblyVersion("1.0.3.0")]
[assembly: AssemblyFileVersion("1.0.3.0")]

namespace FileeSetup
{
    static class Theme
    {
        public static readonly Color Page = Color.FromArgb(246, 245, 241);          // #F6F5F1
        public static readonly Color Surface = Color.FromArgb(255, 255, 255);       // #FFFFFF
        public static readonly Color SurfaceAlt = Color.FromArgb(239, 237, 230);    // #EFEDE6
        public static readonly Color Border = Color.FromArgb(222, 220, 213);        // #DEDCD5
        public static readonly Color Text = Color.FromArgb(31, 30, 29);             // #1F1E1D
        public static readonly Color TextMuted = Color.FromArgb(107, 106, 102);     // #6B6A66
        public static readonly Color Accent = Color.FromArgb(127, 119, 221);        // #7F77DD
        public static readonly Color AccentStrong = Color.FromArgb(95, 89, 166);    // #5F59A6
        public static readonly Color AccentSoft = Color.FromArgb(231, 229, 249);    // #E7E5F9
        public static readonly Color Danger = Color.FromArgb(199, 58, 57);          // #C73A39
    }

    static class Program
    {
        public const string AppName = "Filee Classic";
        public const string ShortName = "Filee Classic";
        public const string AppVersion = "1.0.3";
        public const string AppPublisher = "Filee Classic";
        public const string ExeName = "Filee_Win7.exe";
        public const string RunRegPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
        public const string RunValueName = "FileeWin7Portable";
        public const string UninstallKey = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Filee_Win7";

        [STAThread]
        static int Main(string[] args)
        {
            if (args.Length > 0 && string.Equals(args[0], "--install-files-only", StringComparison.OrdinalIgnoreCase))
            {
                if (args.Length != 2) return 2;
                try
                {
                    string destination = Path.GetFullPath(args[1]);
                    if (Directory.Exists(destination) && Directory.GetFileSystemEntries(destination).Length != 0)
                        throw new InvalidOperationException("Pemasangan berkas saja membutuhkan folder kosong.");
                    PlaceApplication(destination, null);
                    return 0;
                }
                catch (Exception ex)
                {
                    Console.Error.WriteLine(ex.Message);
                    return 1;
                }
            }

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);

            bool uninstallMode = false;
            string selfName = Path.GetFileName(Application.ExecutablePath ?? "");
            if (selfName.IndexOf("uninstall", StringComparison.OrdinalIgnoreCase) >= 0)
            {
                uninstallMode = true;
            }
            foreach (string a in args)
            {
                if (string.Equals(a, "--uninstall", StringComparison.OrdinalIgnoreCase))
                {
                    uninstallMode = true;
                }
            }

            Application.Run(new SetupForm(uninstallMode));
            return 0;
        }

        public static Stream GetEmbedded(string name)
        {
            return Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
        }

        public static void ExtractResource(string resName, string destPath)
        {
            using (Stream s = GetEmbedded(resName))
            {
                if (s == null) throw new FileNotFoundException("Resource tidak ditemukan: " + resName);
                using (FileStream fs = new FileStream(destPath, FileMode.Create, FileAccess.Write))
                {
                    s.CopyTo(fs);
                }
            }
        }

        public static bool UsesReparseDirectory(string path)
        {
            for (DirectoryInfo dir = new DirectoryInfo(path); dir != null; dir = dir.Parent)
            {
                if (dir.Exists && (dir.Attributes & FileAttributes.ReparsePoint) != 0)
                    return true;
            }
            return false;
        }

        public static void RequireTargetClosed(string directory)
        {
            string target = Path.GetFullPath(Path.Combine(directory, ExeName));
            foreach (Process process in Process.GetProcessesByName(Path.GetFileNameWithoutExtension(ExeName)))
            {
                using (process)
                {
                    string executable;
                    try
                    {
                        executable = process.MainModule.FileName;
                    }
                    catch (System.ComponentModel.Win32Exception) { continue; }
                    catch (InvalidOperationException) { continue; }

                    if (string.Equals(executable, target, StringComparison.OrdinalIgnoreCase))
                        throw new InvalidOperationException("Tutup Filee di folder tujuan sebelum melanjutkan.");
                }
            }
        }

        public static void PlaceApplication(string directory, Action<int, string> progress)
        {
            string root = Path.GetFullPath(directory);
            string prefix = root.TrimEnd('\\', '/') + Path.DirectorySeparatorChar;
            if (File.Exists(Path.Combine(root, "portable.flag")))
                throw new InvalidOperationException("Pilih folder lain. Folder tujuan masih dipakai versi portable.");
            if (UsesReparseDirectory(root))
                throw new InvalidOperationException("Folder tujuan berupa tautan atau junction.");
            Directory.CreateDirectory(root);

            using (Stream input = GetEmbedded("Filee_Win7_Payload.zip"))
            {
                if (input == null) throw new InvalidOperationException("Paket aplikasi tidak tersedia.");
                using (ZipArchive archive = new ZipArchive(input, ZipArchiveMode.Read))
                {
                    int total = Math.Max(1, archive.Entries.Count);
                    int done = 0;
                    foreach (ZipArchiveEntry entry in archive.Entries)
                    {
                        string target = Path.GetFullPath(Path.Combine(root, entry.FullName));
                        if (!target.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                            throw new InvalidOperationException("Path paket tidak valid: " + entry.FullName);
                        string relative = target.Substring(prefix.Length);
                        if (relative.StartsWith("filee_data" + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)
                            || string.Equals(relative, "filee_data", StringComparison.OrdinalIgnoreCase)
                            || string.Equals(relative, "portable.flag", StringComparison.OrdinalIgnoreCase))
                            continue;

                        string parent = Path.GetDirectoryName(target);
                        if (UsesReparseDirectory(target) || UsesReparseDirectory(parent)
                            || (File.Exists(target) && (File.GetAttributes(target) & FileAttributes.ReparsePoint) != 0))
                            throw new InvalidOperationException("Path tujuan berupa tautan atau junction.");
                        if (string.IsNullOrEmpty(entry.Name))
                            Directory.CreateDirectory(target);
                        else
                        {
                            Directory.CreateDirectory(parent);
                            entry.ExtractToFile(target, true);
                        }
                        done++;
                        if (progress != null && (done % 40 == 0 || done == total))
                            progress(24 + (int)(50.0 * done / total), "Menyalin komponen (" + done + " / " + total + ")...");
                    }
                }
            }

            if (!File.Exists(Path.Combine(root, ExeName)))
                throw new InvalidOperationException("Paket tidak berisi " + ExeName);
        }

        public static void CreateShortcut(string target, string shortcutPath, string iconPath, string args)
        {
            string ps = string.Format(
                "$ws = New-Object -ComObject WScript.Shell; " +
                "$s = $ws.CreateShortcut('{0}'); " +
                "$s.TargetPath = '{1}'; " +
                "$s.WorkingDirectory = '{2}'; ",
                shortcutPath.Replace("'", "''"),
                target.Replace("'", "''"),
                Path.GetDirectoryName(target).Replace("'", "''")
            );
            if (!string.IsNullOrEmpty(args))
                ps += string.Format("$s.Arguments = '{0}'; ", args.Replace("'", "''"));
            if (!string.IsNullOrEmpty(iconPath))
                ps += string.Format("$s.IconLocation = '{0}'; ", iconPath.Replace("'", "''"));
            ps += "$s.Save()";

            string encoded = Convert.ToBase64String(Encoding.Unicode.GetBytes(ps));
            ProcessStartInfo psi = new ProcessStartInfo("powershell.exe", "-NoProfile -WindowStyle Hidden -EncodedCommand " + encoded);
            psi.CreateNoWindow = true;
            psi.UseShellExecute = false;
            Process p = Process.Start(psi);
            if (p != null) p.WaitForExit(5000);
        }

        public static string GetExistingInstallDir()
        {
            try
            {
                using (RegistryKey rk = Registry.CurrentUser.OpenSubKey(UninstallKey, false))
                {
                    if (rk != null)
                    {
                        string loc = rk.GetValue("InstallLocation") as string ?? "";
                        if (!string.IsNullOrEmpty(loc)) return loc;
                    }
                }
            }
            catch { }
            return "";
        }
    }

    static class GfxUtil
    {
        public static GraphicsPath RoundedRect(Rectangle r, int radius)
        {
            GraphicsPath gp = new GraphicsPath();
            int d = Math.Min(radius * 2, Math.Min(r.Width, r.Height));
            if (d <= 0)
            {
                gp.AddRectangle(r);
                return gp;
            }
            gp.AddArc(r.X, r.Y, d, d, 180, 90);
            gp.AddArc(r.Right - d, r.Y, d, d, 270, 90);
            gp.AddArc(r.Right - d, r.Bottom - d, d, d, 0, 90);
            gp.AddArc(r.X, r.Bottom - d, d, d, 90, 90);
            gp.CloseFigure();
            return gp;
        }
    }

    class PillButton : Control
    {
        public enum Kind { Primary, Soft, Link }
        public Kind ButtonKind { get; set; }
        private bool hovered = false;
        private bool pressed = false;

        public PillButton(string text, Kind kind)
        {
            Text = text;
            ButtonKind = kind;
            Cursor = Cursors.Hand;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
            BackColor = Color.Transparent;
            Font = new Font("Segoe UI", kind == Kind.Link ? 9.5f : 10.5f, FontStyle.Bold);
            Size = kind == Kind.Link ? new Size(180, 32) : new Size(190, 44);
        }

        protected override void OnMouseEnter(EventArgs e) { hovered = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hovered = false; pressed = false; Invalidate(); base.OnMouseLeave(e); }
        protected override void OnMouseDown(MouseEventArgs e) { if (e.Button == MouseButtons.Left) { pressed = true; Invalidate(); } base.OnMouseDown(e); }
        protected override void OnMouseUp(MouseEventArgs e) { pressed = false; Invalidate(); base.OnMouseUp(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.ClearTypeGridFit;

            Rectangle r = new Rectangle(1, 1, Width - 3, Height - 3);
            if (ButtonKind == Kind.Link)
            {
                Color tc = hovered ? Theme.Accent : Theme.AccentStrong;
                TextRenderer.DrawText(g, Text, Font, ClientRectangle, tc, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
                return;
            }

            int rad = r.Height / 2;
            using (GraphicsPath gp = GfxUtil.RoundedRect(r, rad))
            {
                Color bg;
                Color fg;
                if (ButtonKind == Kind.Primary)
                {
                    bg = pressed ? Theme.AccentStrong : (hovered ? Color.FromArgb(110, 102, 206) : Theme.Accent);
                    fg = Color.White;
                    using (SolidBrush br = new SolidBrush(bg)) g.FillPath(br, gp);
                }
                else
                {
                    bg = pressed ? Theme.SurfaceAlt : (hovered ? Theme.SurfaceAlt : Theme.Surface);
                    fg = Theme.Text;
                    using (SolidBrush br = new SolidBrush(bg)) g.FillPath(br, gp);
                    using (Pen pen = new Pen(hovered ? Theme.Accent : Theme.Border, 1.2f)) g.DrawPath(pen, gp);
                }
                TextRenderer.DrawText(g, Text, Font, ClientRectangle, fg, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
            }
        }
    }

    class ChromeButton : Control
    {
        public bool IsClose { get; set; }
        private bool hovered = false;

        public ChromeButton(bool isClose)
        {
            IsClose = isClose;
            Size = new Size(34, 28);
            Cursor = Cursors.Hand;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.SupportsTransparentBackColor, true);
            BackColor = Color.Transparent;
        }

        protected override void OnMouseEnter(EventArgs e) { hovered = true; Invalidate(); base.OnMouseEnter(e); }
        protected override void OnMouseLeave(EventArgs e) { hovered = false; Invalidate(); base.OnMouseLeave(e); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            if (hovered)
            {
                using (GraphicsPath gp = GfxUtil.RoundedRect(new Rectangle(1, 1, Width - 3, Height - 3), 7))
                using (SolidBrush br = new SolidBrush(IsClose ? Theme.Danger : Theme.SurfaceAlt))
                    g.FillPath(br, gp);
            }
            Color stroke = (hovered && IsClose) ? Color.White : Theme.TextMuted;
            using (Pen p = new Pen(stroke, 1.6f))
            {
                p.StartCap = LineCap.Round;
                p.EndCap = LineCap.Round;
                int cx = Width / 2;
                int cy = Height / 2;
                if (IsClose)
                {
                    g.DrawLine(p, cx - 5, cy - 5, cx + 5, cy + 5);
                    g.DrawLine(p, cx + 5, cy - 5, cx - 5, cy + 5);
                }
                else
                {
                    g.DrawLine(p, cx - 5, cy + 1, cx + 5, cy + 1);
                }
            }
        }
    }

    class ShimmerBar : Control
    {
        private int val = 0;
        public int Value
        {
            get { return val; }
            set { val = Math.Max(0, Math.Min(100, value)); Invalidate(); }
        }

        public ShimmerBar()
        {
            Size = new Size(540, 10);
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.ResizeRedraw | ControlStyles.SupportsTransparentBackColor, true);
            BackColor = Color.Transparent;
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            Rectangle track = new Rectangle(0, 1, Width - 1, Height - 2);
            using (GraphicsPath tp = GfxUtil.RoundedRect(track, track.Height / 2))
            using (SolidBrush tb = new SolidBrush(Theme.SurfaceAlt))
                g.FillPath(tb, tp);

            if (val > 0)
            {
                int fw = Math.Max(track.Height, (int)(track.Width * (val / 100.0)));
                Rectangle fill = new Rectangle(track.X, track.Y, Math.Min(track.Width, fw), track.Height);
                using (GraphicsPath fp = GfxUtil.RoundedRect(fill, fill.Height / 2))
                using (SolidBrush fb = new SolidBrush(Theme.Accent))
                    g.FillPath(fb, fp);
            }
        }
    }

    class SetupGraphic : Control
    {
        public enum GraphicMode { DonutLogo, CheckBurst, ErrorBurst }
        public GraphicMode Mode { get; set; }
        private Image logoImg = null;

        public SetupGraphic(GraphicMode mode)
        {
            Mode = mode;
            Size = new Size(88, 88);
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.SupportsTransparentBackColor, true);
            BackColor = Color.Transparent;
            try
            {
                using (Stream s = Program.GetEmbedded("filee.png"))
                    if (s != null) logoImg = Image.FromStream(s);
            }
            catch { }
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            int pad = 6;
            Rectangle rc = new Rectangle(pad, pad, Width - pad * 2, Height - pad * 2);

            if (Mode == GraphicMode.DonutLogo)
            {
                // Draw clean Filee Donut ring + center logo
                Color[] segCols = new Color[] {
                    Theme.Accent,
                    Color.FromArgb(148, 226, 213),
                    Color.FromArgb(137, 180, 250),
                    Color.FromArgb(203, 166, 247),
                    Color.FromArgb(249, 226, 175),
                    Color.FromArgb(166, 227, 161)
                };
                float sweep = 360f / segCols.Length - 6f;
                using (Pen ringPen = new Pen(Theme.Accent, 12f))
                {
                    ringPen.StartCap = LineCap.Round;
                    ringPen.EndCap = LineCap.Round;
                    for (int i = 0; i < segCols.Length; i++)
                    {
                        ringPen.Color = segCols[i];
                        Rectangle arcR = new Rectangle(rc.X + 6, rc.Y + 6, rc.Width - 12, rc.Height - 12);
                        g.DrawArc(ringPen, arcR, -90f + i * (360f / segCols.Length) + 3f, sweep);
                    }
                }
                int inner = rc.Width / 2;
                Rectangle hub = new Rectangle(Width / 2 - inner / 2, Height / 2 - inner / 2, inner, inner);
                using (SolidBrush hb = new SolidBrush(Theme.Surface)) g.FillEllipse(hb, hub);
                using (Pen hp = new Pen(Theme.Border, 1.5f)) g.DrawEllipse(hp, hub);
                if (logoImg != null)
                {
                    int isz = inner - 12;
                    g.DrawImage(logoImg, Width / 2 - isz / 2, Height / 2 - isz / 2, isz, isz);
                }
            }
            else if (Mode == GraphicMode.CheckBurst)
            {
                using (SolidBrush halo = new SolidBrush(Theme.AccentSoft)) g.FillEllipse(halo, new Rectangle(2, 2, Width - 4, Height - 4));
                using (SolidBrush circ = new SolidBrush(Theme.Accent)) g.FillEllipse(circ, new Rectangle(10, 10, Width - 20, Height - 20));
                using (Pen p = new Pen(Color.White, 5f))
                {
                    p.StartCap = LineCap.Round;
                    p.EndCap = LineCap.Round;
                    p.LineJoin = LineJoin.Round;
                    int cx = Width / 2;
                    int cy = Height / 2;
                    g.DrawLines(p, new Point[] {
                        new Point(cx - 15, cy + 1),
                        new Point(cx - 4, cy + 12),
                        new Point(cx + 16, cy - 11)
                    });
                }
            }
            else
            {
                using (SolidBrush circ = new SolidBrush(Theme.Danger)) g.FillEllipse(circ, new Rectangle(10, 10, Width - 20, Height - 20));
                using (Font f = new Font("Segoe UI", 28, FontStyle.Bold))
                    TextRenderer.DrawText(g, "!", f, ClientRectangle, Color.White, TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter);
            }
        }
    }

    public class SetupForm : Form
    {
        [DllImport("user32.dll")]
        static extern bool ReleaseCapture();
        [DllImport("user32.dll")]
        static extern IntPtr SendMessage(IntPtr hWnd, int Msg, int wParam, int lParam);

        private void DragWindow(object sender, MouseEventArgs e)
        {
            if (e.Button == MouseButtons.Left)
            {
                ReleaseCapture();
                SendMessage(this.Handle, 0xA1, 0x2, 0);
            }
        }

        // States: Welcome, Options, Progress, Done, Failed, UninstallConfirm, Uninstalled
        private enum ViewState { Welcome, Options, Progress, Done, Failed, UninstallConfirm, Uninstalled }

        private ViewState state;
        private bool isUninstallMode;
        private bool isBusy = false;
        private bool deleteSettingsOnUninstall = false;
        private string installedExe = "";
        private string existingInstallDir = "";
        private string lastErrorDetails = "";

        private Panel hostPanel = new Panel();
        private ChromeButton btnClose = new ChromeButton(true);
        private ChromeButton btnMin = new ChromeButton(false);

        private TextBox txtDest = new TextBox();
        private CheckBox cbContext = new CheckBox();
        private CheckBox cbStartup = new CheckBox();
        private CheckBox cbDesktop = new CheckBox();
        private CheckBox cbDelSettings = new CheckBox();

        private ShimmerBar bar = new ShimmerBar();
        private Label lblStatus = new Label();
        private Label lblPct = new Label();
        private Label lblProgTitle = new Label();

        public SetupForm(bool uninstallMode)
        {
            isUninstallMode = uninstallMode;
            existingInstallDir = Program.GetExistingInstallDir();
            if (uninstallMode && string.IsNullOrEmpty(existingInstallDir))
            {
                string selfDir = Path.GetDirectoryName(Application.ExecutablePath ?? "");
                if (!string.IsNullOrEmpty(selfDir) && File.Exists(Path.Combine(selfDir, Program.ExeName)))
                {
                    existingInstallDir = selfDir;
                }
            }
            state = uninstallMode ? ViewState.UninstallConfirm : ViewState.Welcome;

            Text = uninstallMode ? ("Hapus " + Program.ShortName) : (Program.ShortName + " Setup");
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            Size = new Size(640, 420);
            BackColor = Theme.Page;
            DoubleBuffered = true;

            try
            {
                using (Stream s = Program.GetEmbedded("filee.ico"))
                    if (s != null) this.Icon = new Icon(s);
            }
            catch { }

            using (GraphicsPath gp = GfxUtil.RoundedRect(new Rectangle(0, 0, Width, Height), 20))
                Region = new Region(gp);

            FormClosing += (s, e) =>
            {
                if (isBusy) e.Cancel = true;
            };

            // Title bar
            Panel titleBar = new Panel { Dock = DockStyle.Top, Height = 42, BackColor = Color.Transparent };
            titleBar.MouseDown += DragWindow;
            Label lblWinTitle = new Label
            {
                Text = uninstallMode ? ("Hapus Instalasi " + Program.ShortName) : (Program.ShortName + " Setup"),
                Font = new Font("Segoe UI", 9f),
                ForeColor = Theme.TextMuted,
                Location = new Point(20, 12),
                AutoSize = true,
                BackColor = Color.Transparent
            };
            lblWinTitle.MouseDown += DragWindow;
            btnMin.Location = new Point(Width - 78, 8);
            btnMin.Click += (s, e) => WindowState = FormWindowState.Minimized;
            btnClose.Location = new Point(Width - 42, 8);
            btnClose.Click += (s, e) => { if (!isBusy) Close(); };
            titleBar.Controls.AddRange(new Control[] { lblWinTitle, btnMin, btnClose });
            Controls.Add(titleBar);

            hostPanel.SetBounds(0, 42, Width, Height - 42);
            hostPanel.BackColor = Color.Transparent;
            hostPanel.MouseDown += DragWindow;
            Controls.Add(hostPanel);

            string defaultDir = !string.IsNullOrEmpty(existingInstallDir)
                ? existingInstallDir
                : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", "Filee");
            txtDest.Text = defaultDir;
            txtDest.Font = new Font("Segoe UI", 9.5f);
            txtDest.BackColor = Theme.Surface;
            txtDest.ForeColor = Theme.Text;

            cbContext.Text = "Tambahkan menu klik kanan Explorer \"Convert with Filee\"";
            cbContext.Checked = true;
            cbStartup.Text = "Jalankan Filee otomatis saat Windows dinyalakan";
            cbStartup.Checked = true;
            cbDesktop.Text = "Buat pintasan (shortcut) di Desktop";
            cbDesktop.Checked = true;

            cbDelSettings.Text = "Hapus juga pengaturan, riwayat & data pengguna (%APPDATA%\\Filee)";
            cbDelSettings.Checked = false;
            cbDelSettings.CheckedChanged += (s, e) => deleteSettingsOnUninstall = cbDelSettings.Checked;

            RenderState();
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            base.OnPaint(e);
            Graphics g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            // Subtle Filee Soft radial warmth + card outline
            using (GraphicsPath gp = GfxUtil.RoundedRect(new Rectangle(0, 0, Width - 1, Height - 1), 20))
            using (Pen borderPen = new Pen(Theme.Border, 1.5f))
            {
                g.DrawPath(borderPen, gp);
            }
        }

        private void RenderState()
        {
            hostPanel.Controls.Clear();
            btnClose.Visible = !isBusy;

            if (state == ViewState.Welcome)
            {
                SetupGraphic logo = new SetupGraphic(SetupGraphic.GraphicMode.DonutLogo);
                logo.Location = new Point((Width - logo.Width) / 2, 24);

                Label lblName = new Label
                {
                    Text = "Filee Classic",
                    Font = new Font("Segoe UI", 21, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    AutoSize = true,
                    BackColor = Color.Transparent
                };
                Label lblVer = new Label
                {
                    Text = "v" + Program.AppVersion,
                    Font = new Font("Segoe UI", 9, FontStyle.Bold),
                    ForeColor = Theme.AccentStrong,
                    BackColor = Theme.AccentSoft,
                    Padding = new Padding(7, 2, 7, 2),
                    AutoSize = true
                };
                hostPanel.Controls.Add(lblName);
                hostPanel.Controls.Add(lblVer);
                int totalW = lblName.PreferredWidth + 8 + lblVer.PreferredWidth;
                int startX = (Width - totalW) / 2;
                lblName.Location = new Point(startX, 124);
                lblVer.Location = new Point(startX + lblName.PreferredWidth + 8, 134);

                Label lblSub = new Label
                {
                    Text = !string.IsNullOrEmpty(existingInstallDir)
                        ? "Perbarui instalasi Filee di Windows 7 SP1 Anda ke versi terbaru."
                        : "Konverter file offline lossless & Donut Menu cepat untuk Windows 7 SP1.",
                    Font = new Font("Segoe UI", 10f),
                    ForeColor = Theme.TextMuted,
                    TextAlign = ContentAlignment.TopCenter,
                    Size = new Size(480, 42),
                    Location = new Point((Width - 480) / 2, 174),
                    BackColor = Color.Transparent
                };

                PillButton btnInstall = new PillButton(
                    !string.IsNullOrEmpty(existingInstallDir) ? "Perbarui Filee Classic" : "Pasang Filee Classic",
                    PillButton.Kind.Primary
                );
                btnInstall.Size = new Size(240, 46);
                btnInstall.Location = new Point((Width - btnInstall.Width) / 2, 232);
                btnInstall.Click += (s, e) => BeginInstall();

                PillButton btnOpts = new PillButton("Opsi Instalasi  ^", PillButton.Kind.Link);
                btnOpts.Size = new Size(180, 32);
                btnOpts.Location = new Point((Width - btnOpts.Width) / 2, 286);
                btnOpts.Click += (s, e) => { state = ViewState.Options; RenderState(); };

                Label lblFoot = new Label
                {
                    Text = "Gratis & Offline  •  Mendukung Windows 7 SP1 64-bit",
                    Font = new Font("Segoe UI", 8.5f),
                    ForeColor = Theme.TextMuted,
                    TextAlign = ContentAlignment.MiddleCenter,
                    Size = new Size(480, 22),
                    Location = new Point((Width - 480) / 2, hostPanel.Height - 34),
                    BackColor = Color.Transparent
                };

                hostPanel.Controls.AddRange(new Control[] { logo, lblSub, btnInstall, btnOpts, lblFoot });
            }
            else if (state == ViewState.Options)
            {
                Panel sheet = new Panel
                {
                    Location = new Point(16, 4),
                    Size = new Size(Width - 32, hostPanel.Height - 16),
                    BackColor = Theme.Surface
                };
                sheet.Paint += (s, ev) =>
                {
                    ev.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                    using (GraphicsPath gp = GfxUtil.RoundedRect(new Rectangle(0, 0, sheet.Width - 1, sheet.Height - 1), 16))
                    using (Pen p = new Pen(Theme.Border, 1f))
                        ev.Graphics.DrawPath(p, gp);
                };

                Label lblH = new Label
                {
                    Text = "Opsi Instalasi",
                    Font = new Font("Segoe UI", 13, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    Location = new Point(22, 16),
                    AutoSize = true
                };
                PillButton btnHide = new PillButton("Sembunyikan Opsi  v", PillButton.Kind.Link);
                btnHide.Size = new Size(165, 30);
                btnHide.Location = new Point(sheet.Width - 182, 14);
                btnHide.Click += (s, e) => { state = ViewState.Welcome; RenderState(); };

                Label lblDir = new Label
                {
                    Text = "Folder Instalasi:",
                    Font = new Font("Segoe UI", 9f, FontStyle.Bold),
                    ForeColor = Theme.TextMuted,
                    Location = new Point(22, 58),
                    AutoSize = true
                };
                txtDest.SetBounds(22, 80, sheet.Width - 134, 26);
                PillButton btnBrowse = new PillButton("Pilih...", PillButton.Kind.Soft);
                btnBrowse.Font = new Font("Segoe UI", 9f, FontStyle.Bold);
                btnBrowse.Size = new Size(84, 30);
                btnBrowse.Location = new Point(sheet.Width - 104, 78);
                btnBrowse.Click += (s, e) =>
                {
                    using (FolderBrowserDialog fbd = new FolderBrowserDialog())
                    {
                        fbd.SelectedPath = txtDest.Text;
                        if (fbd.ShowDialog() == DialogResult.OK)
                            txtDest.Text = fbd.SelectedPath.EndsWith("Filee", StringComparison.OrdinalIgnoreCase)
                                ? fbd.SelectedPath
                                : Path.Combine(fbd.SelectedPath, "Filee");
                    }
                };

                Font chkFont = new Font("Segoe UI", 9.5f);
                cbContext.Font = chkFont; cbContext.ForeColor = Theme.Text; cbContext.SetBounds(24, 126, sheet.Width - 48, 26);
                cbStartup.Font = chkFont; cbStartup.ForeColor = Theme.Text; cbStartup.SetBounds(24, 158, sheet.Width - 48, 26);
                cbDesktop.Font = chkFont; cbDesktop.ForeColor = Theme.Text; cbDesktop.SetBounds(24, 190, sheet.Width - 48, 26);

                Label lblNote = new Label
                {
                    Text = "Pengaturan tambahan seperti pemicu Donut & tema dapat diubah kapan saja di aplikasi.",
                    Font = new Font("Segoe UI", 8.5f),
                    ForeColor = Theme.TextMuted,
                    Size = new Size(sheet.Width - 44, 34),
                    Location = new Point(22, 226)
                };

                Label lblSpace = new Label
                {
                    Text = "Estimasi ruang disk: ~480 MB",
                    Font = new Font("Segoe UI", 8.5f),
                    ForeColor = Theme.TextMuted,
                    Location = new Point(22, sheet.Height - 44),
                    AutoSize = true
                };
                PillButton btnGo = new PillButton("Pasang Filee Classic", PillButton.Kind.Primary);
                btnGo.Size = new Size(210, 42);
                btnGo.Location = new Point(sheet.Width - 230, sheet.Height - 56);
                btnGo.Click += (s, e) => BeginInstall();

                sheet.Controls.AddRange(new Control[] {
                    lblH, btnHide, lblDir, txtDest, btnBrowse,
                    cbContext, cbStartup, cbDesktop, lblNote, lblSpace, btnGo
                });
                hostPanel.Controls.Add(sheet);
            }
            else if (state == ViewState.Progress)
            {
                SetupGraphic logo = new SetupGraphic(SetupGraphic.GraphicMode.DonutLogo);
                logo.Location = new Point((Width - logo.Width) / 2, 54);

                lblProgTitle = new Label
                {
                    Text = isUninstallMode ? "Sedang menghapus Filee..." : "Sedang memasang Filee...",
                    Font = new Font("Segoe UI", 14, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    TextAlign = ContentAlignment.MiddleCenter,
                    Size = new Size(520, 32),
                    Location = new Point((Width - 520) / 2, 162),
                    BackColor = Color.Transparent
                };

                lblStatus = new Label
                {
                    Text = "Menyiapkan...",
                    Font = new Font("Segoe UI", 9.5f),
                    ForeColor = Theme.TextMuted,
                    Size = new Size(460, 22),
                    Location = new Point(44, hostPanel.Height - 74),
                    BackColor = Color.Transparent
                };
                lblPct = new Label
                {
                    Text = "0%",
                    Font = new Font("Segoe UI", 9.5f, FontStyle.Bold),
                    ForeColor = Theme.TextMuted,
                    TextAlign = ContentAlignment.TopRight,
                    Size = new Size(60, 22),
                    Location = new Point(Width - 104, hostPanel.Height - 74),
                    BackColor = Color.Transparent
                };
                bar.Value = 0;
                bar.SetBounds(44, hostPanel.Height - 44, Width - 88, 10);

                hostPanel.Controls.AddRange(new Control[] { logo, lblProgTitle, lblStatus, lblPct, bar });
            }
            else if (state == ViewState.Done)
            {
                SetupGraphic chk = new SetupGraphic(SetupGraphic.GraphicMode.CheckBurst);
                chk.Location = new Point((Width - chk.Width) / 2, 42);

                Label lblT = new Label
                {
                    Text = "Filee Classic berhasil dipasang!",
                    Font = new Font("Segoe UI", 18, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    TextAlign = ContentAlignment.MiddleCenter,
                    Size = new Size(520, 38),
                    Location = new Point((Width - 520) / 2, 142),
                    BackColor = Color.Transparent
                };
                Label lblD = new Label
                {
                    Text = "Terpasang di: " + Path.GetDirectoryName(installedExe) + "\nTahan Ctrl atau Ctrl+Seret file di Windows Explorer untuk membuka Donut Menu.",
                    Font = new Font("Segoe UI", 9.5f),
                    ForeColor = Theme.TextMuted,
                    TextAlign = ContentAlignment.TopCenter,
                    Size = new Size(500, 56),
                    Location = new Point((Width - 500) / 2, 188),
                    BackColor = Color.Transparent
                };

                PillButton btnDoneClose = new PillButton("Tutup", PillButton.Kind.Soft);
                btnDoneClose.Size = new Size(130, 44);
                btnDoneClose.Location = new Point(Width / 2 - 175, hostPanel.Height - 72);
                btnDoneClose.Click += (s, e) => Close();

                PillButton btnLaunch = new PillButton("Buka Jendela Filee", PillButton.Kind.Primary);
                btnLaunch.Size = new Size(220, 44);
                btnLaunch.Location = new Point(Width / 2 - 30, hostPanel.Height - 72);
                btnLaunch.Click += (s, e) =>
                {
                    if (File.Exists(installedExe))
                    {
                        try { Process.Start(installedExe); } catch { }
                    }
                    Close();
                };

                hostPanel.Controls.AddRange(new Control[] { chk, lblT, lblD, btnDoneClose, btnLaunch });
            }
            else if (state == ViewState.Failed)
            {
                SetupGraphic errG = new SetupGraphic(SetupGraphic.GraphicMode.ErrorBurst);
                errG.Location = new Point((Width - errG.Width) / 2, 26);

                Label lblT = new Label
                {
                    Text = isUninstallMode ? "Penghapusan gagal" : "Instalasi gagal",
                    Font = new Font("Segoe UI", 16, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    TextAlign = ContentAlignment.MiddleCenter,
                    Size = new Size(520, 34),
                    Location = new Point((Width - 520) / 2, 120),
                    BackColor = Color.Transparent
                };
                TextBox txtErr = new TextBox
                {
                    Multiline = true,
                    ReadOnly = true,
                    ScrollBars = ScrollBars.Vertical,
                    Text = lastErrorDetails,
                    BackColor = Theme.Surface,
                    ForeColor = Theme.Danger,
                    Font = new Font("Segoe UI", 9f),
                    Size = new Size(520, 110),
                    Location = new Point((Width - 520) / 2, 164)
                };

                PillButton btnCopy = new PillButton("Salin Detail", PillButton.Kind.Soft);
                btnCopy.Size = new Size(140, 44);
                btnCopy.Location = new Point(Width / 2 - 155, hostPanel.Height - 70);
                btnCopy.Click += (s, e) =>
                {
                    try { Clipboard.SetText(lastErrorDetails); btnCopy.Text = "Tersalin!"; } catch { }
                };
                PillButton btnCls = new PillButton("Tutup", PillButton.Kind.Primary);
                btnCls.Size = new Size(140, 44);
                btnCls.Location = new Point(Width / 2 + 15, hostPanel.Height - 70);
                btnCls.Click += (s, e) => Close();

                hostPanel.Controls.AddRange(new Control[] { errG, lblT, txtErr, btnCopy, btnCls });
            }
            else if (state == ViewState.UninstallConfirm)
            {
                SetupGraphic logo = new SetupGraphic(SetupGraphic.GraphicMode.DonutLogo);
                logo.Size = new Size(76, 76);
                logo.Location = new Point((Width - 76) / 2, 18);

                Label lblT = new Label
                {
                    Text = "Hapus Filee Classic?",
                    Font = new Font("Segoe UI", 18, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    TextAlign = ContentAlignment.MiddleCenter,
                    Size = new Size(500, 36),
                    Location = new Point((Width - 500) / 2, 102),
                    BackColor = Color.Transparent
                };
                string showDir = !string.IsNullOrEmpty(existingInstallDir)
                    ? existingInstallDir
                    : (Path.GetDirectoryName(Application.ExecutablePath) ?? "");
                Label lblD = new Label
                {
                    Text = "Aplikasi " + Program.AppName + " akan dihapus dari:\n" + showDir,
                    Font = new Font("Segoe UI", 9.5f),
                    ForeColor = Theme.TextMuted,
                    TextAlign = ContentAlignment.TopCenter,
                    Size = new Size(520, 42),
                    Location = new Point((Width - 520) / 2, 142),
                    BackColor = Color.Transparent
                };

                Panel optCard = new Panel
                {
                    Size = new Size(510, 76),
                    Location = new Point((Width - 510) / 2, 196),
                    BackColor = Theme.Surface
                };
                optCard.Paint += (s, ev) =>
                {
                    ev.Graphics.SmoothingMode = SmoothingMode.AntiAlias;
                    using (GraphicsPath gp = GfxUtil.RoundedRect(new Rectangle(0, 0, optCard.Width - 1, optCard.Height - 1), 14))
                    using (Pen p = new Pen(Theme.Border, 1f))
                        ev.Graphics.DrawPath(p, gp);
                };
                cbDelSettings.Font = new Font("Segoe UI", 9.5f, FontStyle.Bold);
                cbDelSettings.ForeColor = Theme.Text;
                cbDelSettings.SetBounds(16, 12, 476, 24);
                Label lblCap = new Label
                {
                    Text = "Jika tidak dicentang, pengaturan & pintasan Anda akan tetap disimpan untuk instalasi ulang.",
                    Font = new Font("Segoe UI", 8.5f),
                    ForeColor = Theme.TextMuted,
                    Location = new Point(36, 38),
                    Size = new Size(456, 30)
                };
                optCard.Controls.AddRange(new Control[] { cbDelSettings, lblCap });

                PillButton btnCancel = new PillButton("Batal", PillButton.Kind.Soft);
                btnCancel.Size = new Size(135, 44);
                btnCancel.Location = new Point(Width / 2 - 165, hostPanel.Height - 70);
                btnCancel.Click += (s, e) => Close();

                PillButton btnUninst = new PillButton("Hapus Filee Classic", PillButton.Kind.Primary);
                btnUninst.Size = new Size(210, 44);
                btnUninst.Location = new Point(Width / 2 - 15, hostPanel.Height - 70);
                btnUninst.Click += (s, e) => BeginUninstall();

                hostPanel.Controls.AddRange(new Control[] { logo, lblT, lblD, optCard, btnCancel, btnUninst });
            }
            else if (state == ViewState.Uninstalled)
            {
                SetupGraphic chk = new SetupGraphic(SetupGraphic.GraphicMode.CheckBurst);
                chk.Location = new Point((Width - chk.Width) / 2, 44);

                Label lblT = new Label
                {
                    Text = "Filee Classic telah dihapus",
                    Font = new Font("Segoe UI", 18, FontStyle.Bold),
                    ForeColor = Theme.Text,
                    TextAlign = ContentAlignment.MiddleCenter,
                    Size = new Size(500, 38),
                    Location = new Point((Width - 500) / 2, 144),
                    BackColor = Color.Transparent
                };
                Label lblD = new Label
                {
                    Text = deleteSettingsOnUninstall
                        ? "Komponen program dihapus. Pengaturan lama dipindah ke cadangan di folder AppData."
                        : "Komponen program dihapus. File pengguna dan uninstaller yang sedang berjalan tetap tersimpan.",
                    Font = new Font("Segoe UI", 9.5f),
                    ForeColor = Theme.TextMuted,
                    TextAlign = ContentAlignment.TopCenter,
                    Size = new Size(490, 48),
                    Location = new Point((Width - 490) / 2, 190),
                    BackColor = Color.Transparent
                };

                PillButton btnCls = new PillButton("Tutup", PillButton.Kind.Primary);
                btnCls.Size = new Size(160, 44);
                btnCls.Location = new Point((Width - 160) / 2, hostPanel.Height - 72);
                btnCls.Click += (s, e) => Close();

                hostPanel.Controls.AddRange(new Control[] { chk, lblT, lblD, btnCls });
            }
        }

        private bool ValidateDestination(out string destDir)
        {
            destDir = txtDest.Text.Trim();
            if (string.IsNullOrEmpty(destDir) || destDir.IndexOfAny(Path.GetInvalidPathChars()) >= 0)
            {
                MessageBox.Show("Folder tujuan instalasi tidak valid.", "Lokasi Tidak Valid", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return false;
            }
            try
            {
                destDir = Path.GetFullPath(destDir);
                bool existed = Directory.Exists(destDir);
                Directory.CreateDirectory(destDir);
                string probe = Path.Combine(destDir, ".filee_write_test_" + Guid.NewGuid().ToString("N"));
                using (new FileStream(probe, FileMode.CreateNew, FileAccess.Write, FileShare.None, 4096, FileOptions.DeleteOnClose)) { }
                if (!existed)
                {
                    try { Directory.Delete(destDir, false); } catch { }
                }
                return true;
            }
            catch (UnauthorizedAccessException)
            {
                MessageBox.Show(
                    "Folder tujuan memerlukan hak akses Administrator:\n" + destDir + "\n\nPilih folder lain atau jalankan sebagai Administrator.",
                    "Izin Folder Diperlukan",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Warning
                );
                return false;
            }
            catch (Exception ex)
            {
                MessageBox.Show("Folder tujuan tidak dapat digunakan:\n" + ex.Message, "Lokasi Tidak Valid", MessageBoxButtons.OK, MessageBoxIcon.Warning);
                return false;
            }
        }

        private void BeginInstall()
        {
            string destDir;
            if (!ValidateDestination(out destDir)) return;
            isBusy = true;
            state = ViewState.Progress;
            RenderState();
            ThreadPool.QueueUserWorkItem(_ => DoInstall(destDir));
        }

        private void BeginUninstall()
        {
            isBusy = true;
            state = ViewState.Progress;
            RenderState();
            ThreadPool.QueueUserWorkItem(_ => DoUninstall());
        }

        private void Report(int pct, string msg)
        {
            if (InvokeRequired) { Invoke(new Action(() => Report(pct, msg))); return; }
            bar.Value = pct;
            lblStatus.Text = msg;
            lblPct.Text = pct + "%";
        }

        private void DoInstall(string destDir)
        {
            try
            {
                Report(8, "Memeriksa folder instalasi...");
                Program.RequireTargetClosed(destDir);
                Program.PlaceApplication(destDir, Report);
                installedExe = Path.Combine(destDir, Program.ExeName);

                Report(78, "Membuat uninstaller...");
                string icoPath = Path.Combine(destDir, "assets", "filee.ico");

                string uninstExe = Path.Combine(destDir, "Uninstall.exe");
                File.Copy(Application.ExecutablePath, uninstExe, true);

                Report(86, "Membuat pintasan Desktop & Start Menu...");
                string startMenu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Filee");
                Directory.CreateDirectory(startMenu);
                Program.CreateShortcut(installedExe, Path.Combine(startMenu, Program.AppName + ".lnk"), icoPath, "");
                Program.CreateShortcut(uninstExe, Path.Combine(startMenu, "Hapus " + Program.AppName + ".lnk"), icoPath, "--uninstall");

                if (cbDesktop.Checked)
                {
                    string desktop = Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory);
                    Program.CreateShortcut(installedExe, Path.Combine(desktop, "Filee Classic.lnk"), icoPath, "");
                }

                Report(93, "Menerapkan integrasi Windows Explorer & Startup...");
                if (cbContext.Checked)
                {
                    foreach (string sub in new string[] { @"Software\Classes\*\shell\FileeConvert", @"Software\Classes\Directory\shell\FileeConvert" })
                    {
                        using (RegistryKey rk = Registry.CurrentUser.CreateSubKey(sub))
                        {
                            rk.SetValue("", "Convert with Filee");
                            rk.SetValue("Icon", "\"" + installedExe + "\",0");
                        }
                        using (RegistryKey rk = Registry.CurrentUser.CreateSubKey(sub + @"\command"))
                        {
                            rk.SetValue("", "\"" + installedExe + "\" \"%1\"");
                        }
                    }
                }

                if (cbStartup.Checked)
                {
                    using (RegistryKey rk = Registry.CurrentUser.CreateSubKey(Program.RunRegPath))
                    {
                        rk.SetValue(Program.RunValueName, "\"" + installedExe + "\" --tray");
                    }
                }
                else
                {
                    using (RegistryKey rk = Registry.CurrentUser.OpenSubKey(Program.RunRegPath, true))
                    {
                        if (rk != null)
                        {
                            rk.DeleteValue(Program.RunValueName, false);
                            rk.DeleteValue("Filee_Win7", false);
                        }
                    }
                }

                Report(97, "Mendaftarkan ke Control Panel (Programs and Features)...");
                using (RegistryKey rk = Registry.CurrentUser.CreateSubKey(Program.UninstallKey))
                {
                    rk.SetValue("DisplayName", Program.AppName);
                    rk.SetValue("DisplayVersion", Program.AppVersion);
                    rk.SetValue("Publisher", Program.AppPublisher);
                    rk.SetValue("DisplayIcon", installedExe);
                    rk.SetValue("InstallLocation", destDir);
                    rk.SetValue("UninstallString", "\"" + uninstExe + "\" --uninstall");
                    rk.SetValue("NoModify", 1, RegistryValueKind.DWord);
                    rk.SetValue("NoRepair", 1, RegistryValueKind.DWord);
                }

                // Start in tray mode so the background monitor is ready without
                // opening the donut menu or dashboard on top of the user's work.
                try { Process.Start(installedExe, "--tray"); } catch { }

                Report(100, "Selesai!");
                Invoke(new Action(() => { isBusy = false; state = ViewState.Done; RenderState(); }));
            }
            catch (Exception ex)
            {
                lastErrorDetails = ex.ToString();
                Invoke(new Action(() => { isBusy = false; state = ViewState.Failed; RenderState(); }));
            }
        }

        private void DoUninstall()
        {
            try
            {
                Report(15, "Memeriksa folder instalasi...");
                string installDir = existingInstallDir;
                if (string.IsNullOrEmpty(installDir))
                    throw new InvalidOperationException("Lokasi instalasi Filee tidak ditemukan.");
                Program.RequireTargetClosed(installDir);
                RemoveInstalledFiles(installDir);

                Report(35, "Menghapus integrasi klik kanan Explorer & Startup...");
                string[] keys = new string[] {
                    @"Software\Classes\*\shell\FileeConvert\command",
                    @"Software\Classes\*\shell\FileeConvert",
                    @"Software\Classes\Directory\shell\FileeConvert\command",
                    @"Software\Classes\Directory\shell\FileeConvert",
                    Program.UninstallKey
                };
                foreach (string k in keys)
                {
                    try { Registry.CurrentUser.DeleteSubKey(k, false); } catch { }
                }
                try
                {
                    using (RegistryKey rk = Registry.CurrentUser.OpenSubKey(Program.RunRegPath, true))
                    {
                        if (rk != null)
                        {
                            rk.DeleteValue(Program.RunValueName, false);
                            rk.DeleteValue("Filee_Win7", false);
                        }
                    }
                }
                catch { }

                Report(55, "Menghapus pintasan Desktop & Start Menu...");
                string desktopLnk = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Filee.lnk");
                try { if (File.Exists(desktopLnk)) File.Delete(desktopLnk); } catch { }
                string desktopLnk2 = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), "Filee Classic.lnk");
                try { if (File.Exists(desktopLnk2)) File.Delete(desktopLnk2); } catch { }
                string startMenu = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), "Filee");
                DeleteKnownFiles(startMenu, Program.AppName + ".lnk", "Hapus " + Program.AppName + ".lnk");

                if (deleteSettingsOnUninstall)
                {
                    Report(75, "Menghapus pengaturan & riwayat pengguna...");
                    string appDataDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData), "Filee");
                    BackupUserSettings(appDataDir);
                }

                Report(100, "Selesai!");
                Invoke(new Action(() => { isBusy = false; state = ViewState.Uninstalled; RenderState(); }));
            }
            catch (Exception ex)
            {
                lastErrorDetails = ex.ToString();
                Invoke(new Action(() => { isBusy = false; state = ViewState.Failed; RenderState(); }));
            }
        }

        private static void DeleteKnownFiles(string directory, params string[] names)
        {
            if (!Directory.Exists(directory) || Program.UsesReparseDirectory(directory)) return;
            foreach (string name in names)
                File.Delete(Path.Combine(directory, name));
            if (Directory.GetFileSystemEntries(directory).Length == 0)
                Directory.Delete(directory, false);
        }

        private static void BackupUserSettings(string directory)
        {
            if (!Directory.Exists(directory) || Program.UsesReparseDirectory(directory)) return;
            string backup = directory + "_Backup_" + Guid.NewGuid().ToString("N");
            string[] names = { "settings.json", "history.json", "filee.log", "filee.log.1", "filee.log.2", "filee.log.3" };
            foreach (string name in names)
            {
                string original = Path.Combine(directory, name);
                if (File.Exists(original) && (File.GetAttributes(original) & FileAttributes.ReparsePoint) == 0)
                {
                    Directory.CreateDirectory(backup);
                    File.Move(original, Path.Combine(backup, name));
                }
            }
        }

        private static void RemoveInstalledFiles(string installDir)
        {
            string root = Path.GetFullPath(installDir);
            if (!File.Exists(Path.Combine(root, Program.ExeName)) || Program.UsesReparseDirectory(root))
                throw new InvalidOperationException("Folder instalasi Filee tidak dapat diverifikasi.");
            string prefix = root.TrimEnd('\\', '/') + Path.DirectorySeparatorChar;
            var files = new System.Collections.Generic.List<string>();
            using (Stream stream = Program.GetEmbedded("Filee_Win7_Payload.zip"))
            {
                if (stream == null) throw new InvalidOperationException("Daftar file instalasi tidak tersedia.");
                using (var archive = new ZipArchive(stream, ZipArchiveMode.Read))
                    foreach (ZipArchiveEntry entry in archive.Entries)
                        if (!string.IsNullOrEmpty(entry.Name)) files.Add(entry.FullName);
            }
            files.Add(Path.Combine("assets", "filee.ico"));
            files.Add(Path.Combine("assets", "filee.png"));
            foreach (string relative in files)
            {
                string target = Path.GetFullPath(Path.Combine(root, relative));
                if (!target.StartsWith(prefix, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidOperationException("Path paket tidak valid.");
                string local = target.Substring(prefix.Length);
                if (local.StartsWith("filee_data" + Path.DirectorySeparatorChar, StringComparison.OrdinalIgnoreCase)
                    || string.Equals(local, "portable.flag", StringComparison.OrdinalIgnoreCase)
                    || string.Equals(target, Application.ExecutablePath, StringComparison.OrdinalIgnoreCase))
                    continue;
                if (File.Exists(target) && !Program.UsesReparseDirectory(Path.GetDirectoryName(target)))
                    File.Delete(target);
            }
        }
    }
}
