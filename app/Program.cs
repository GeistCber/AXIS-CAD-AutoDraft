using System;
using System.Diagnostics;
using System.IO;
using System.Net;
using System.Text;
using System.Threading;

namespace Axis
{
    internal static class Program
    {
        static readonly string Root = Path.GetFullPath(Path.Combine(AppDomain.CurrentDomain.BaseDirectory, @"..\.."));
        const string Url = "http://127.0.0.1:18573/";

        static bool Alive()
        {
            using (var tcp = new System.Net.Sockets.TcpClient())
            {
                try
                {
                    var result = tcp.BeginConnect(IPAddress.Loopback, 18573, null, null);
                    if (!result.AsyncWaitHandle.WaitOne(180)) return false;
                    tcp.EndConnect(result);
                }
                catch (System.Net.Sockets.SocketException) { return false; }
            }
            var req = (HttpWebRequest)WebRequest.Create(Url + "api/health");
            req.Timeout = 2500;
            req.Proxy = null;
            try
            {
                using (var response = req.GetResponse())
                using (var stream = new StreamReader(response.GetResponseStream(), Encoding.UTF8))
                {
                    var data = stream.ReadToEnd();
                    if (data.Contains("AXIS-STEP-1") && data.IndexOf(Root.Replace("\\", "\\\\"), StringComparison.OrdinalIgnoreCase) >= 0)
                        return true;
                }
            }
            catch (WebException ex) when (ex.Status == WebExceptionStatus.ConnectFailure) { return false; }
            throw new InvalidOperationException("本地端口 18573 已有其他服务，请先确认占用程序。");
        }

        static int Main(string[] args)
        {
            Console.OutputEncoding = Encoding.UTF8;
            try
            {
                bool headless = Array.IndexOf(args, "--headless") >= 0;
                var py = Path.Combine(Root, @".venv\Scripts\python.exe");
                if (!File.Exists(py)) throw new FileNotFoundException("首次启动请先运行 Setup.cmd 初始化本地运行环境。");
                if (!Alive())
                {
                    var start = new ProcessStartInfo(py, @"app\server.py --parent "+Process.GetCurrentProcess().Id)
                    {
                        WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = true
                    };
                    start.EnvironmentVariables["PYTHONUTF8"] = "1";
                    start.EnvironmentVariables["AXIS_PORT"] = "18573";
                    var server = Process.Start(start);
                    for (int i=0; i<40 && !server.HasExited && !Alive(); i++) Thread.Sleep(150);
                    if (server.HasExited || !Alive()) throw new Exception("工作台启动失败，请运行 Setup.cmd 检查依赖。");
                    Console.WriteLine("AXIS   " + Url + "   保持窗口开启，按 Ctrl+C 关闭服务。");
                    if (!headless) Process.Start(Url);
                    server.WaitForExit();
                    return server.ExitCode;
                }
                Console.WriteLine("AXIS   " + Url);
                if (!headless) Process.Start(Url);
                return 0;
            }
            catch (Exception e)
            {
                Console.Error.WriteLine(e.Message);
                if (Array.IndexOf(args, "--headless") < 0 && !Console.IsInputRedirected)
                {
                    Console.WriteLine("按回车退出");
                    Console.ReadLine();
                }
                return 1;
            }
        }
    }
}
