using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;

namespace ForceOps
{
    public class LockingProcessInfo
    {
        public int Pid { get; set; }
        public string Name { get; set; }
        public string Description { get; set; }
        public string Source { get; set; }
        public string ExecutablePath { get; set; }
        public double MemoryMB { get; set; }
    }

    public static class Win32Native
    {
        private const int RmRebootReasonNone = 0;
        private const int CchRmMaxAppName = 255;
        private const int CchRmMaxSvcName = 63;
        private const int ErrorMoreData = 234;
        private const int RmBatchSize = 100;
        private const int CopyBufferBytes = 1024 * 1024;
        private const uint MoveFileDelayUntilReboot = 0x00000004;

        [StructLayout(LayoutKind.Sequential)]
        private struct RM_UNIQUE_PROCESS
        {
            public int dwProcessId;
            public System.Runtime.InteropServices.ComTypes.FILETIME ProcessStartTime;
        }

        private enum RM_APP_TYPE
        {
            RmUnknownApp = 0, RmMainWindow = 1, RmOtherWindow = 2,
            RmService = 3, RmExplorer = 4, RmConsole = 5, RmCritical = 1000
        }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        private struct RM_PROCESS_INFO
        {
            public RM_UNIQUE_PROCESS Process;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = CchRmMaxAppName + 1)]
            public string strAppName;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = CchRmMaxSvcName + 1)]
            public string strServiceShortName;
            public RM_APP_TYPE ApplicationType;
            public uint AppStatus;
            public uint TSSessionId;
            [MarshalAs(UnmanagedType.Bool)]
            public bool bRestartable;
        }

        [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
        private static extern int RmStartSession(out uint pSessionHandle, int dwSessionFlags, string strSessionKey);

        [DllImport("rstrtmgr.dll", CharSet = CharSet.Unicode)]
        private static extern int RmRegisterResources(
            uint pSessionHandle, uint nFiles, string[] rgsFilenames,
            uint nApplications, [In] RM_UNIQUE_PROCESS[] rgApplications,
            uint nServices, string[] rgsServiceNames);

        [DllImport("rstrtmgr.dll")]
        private static extern int RmGetList(
            uint dwSessionHandle, out uint pnProcInfoNeeded, ref uint pnProcInfo,
            [In, Out] RM_PROCESS_INFO[] rgAffectedApps, ref uint lpdwRebootReasons);

        [DllImport("rstrtmgr.dll")]
        private static extern int RmEndSession(uint pSessionHandle);

        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool MoveFileExW(string lpExistingFileName, string lpNewFileName, uint dwFlags);

        public static List<LockingProcessInfo> GetLockingProcessesRM(string[] filePaths)
        {
            var results = new Dictionary<int, LockingProcessInfo>();
            if (filePaths == null || filePaths.Length == 0) return new List<LockingProcessInfo>();
            for (int offset = 0; offset < filePaths.Length; offset += RmBatchSize)
            {
                int count = Math.Min(RmBatchSize, filePaths.Length - offset);
                var batch = new string[count];
                Array.Copy(filePaths, offset, batch, 0, count);
                QueryBatchLocks(batch, results);
            }
            return new List<LockingProcessInfo>(results.Values);
        }

        private static void QueryBatchLocks(string[] batch, Dictionary<int, LockingProcessInfo> results)
        {
            uint handle;
            if (RmStartSession(out handle, 0, Guid.NewGuid().ToString()) != 0) return;
            try
            {
                if (RmRegisterResources(handle, (uint)batch.Length, batch, 0, null, 0, null) != 0) return;
                uint needed = 0, count = 0, reasons = RmRebootReasonNone;
                if (RmGetList(handle, out needed, ref count, null, ref reasons) != ErrorMoreData || needed == 0) return;
                var entries = new RM_PROCESS_INFO[needed];
                count = needed;
                if (RmGetList(handle, out needed, ref count, entries, ref reasons) != 0) return;
                for (int i = 0; i < count; i++)
                {
                    int pid = entries[i].Process.dwProcessId;
                    if (!results.ContainsKey(pid)) results[pid] = BuildLockInfo(entries[i]);
                }
            }
            finally { RmEndSession(handle); }
        }

        private static LockingProcessInfo BuildLockInfo(RM_PROCESS_INFO entry)
        {
            var info = new LockingProcessInfo
            {
                Pid = entry.Process.dwProcessId,
                Description = entry.strAppName ?? string.Empty,
                Source = "RestartManager",
                ExecutablePath = string.Empty
            };
            try
            {
                using (var proc = Process.GetProcessById(info.Pid))
                {
                    info.Name = proc.ProcessName;
                    info.MemoryMB = Math.Round(proc.WorkingSet64 / (1024.0 * 1024.0), 1);
                    try { info.ExecutablePath = proc.MainModule.FileName; } catch { }
                }
            }
            catch { info.Name = info.Description; }
            return info;
        }

        public static bool ScheduleDeleteOnReboot(string path) =>
            MoveFileExW(path, null, MoveFileDelayUntilReboot);

        public static void CopyFileShared(string source, string destination)
        {
            string destDir = Path.GetDirectoryName(destination);
            if (!string.IsNullOrEmpty(destDir) && !Directory.Exists(destDir)) Directory.CreateDirectory(destDir);
            using (var src = new FileStream(source, FileMode.Open, FileAccess.Read, FileShare.ReadWrite | FileShare.Delete))
            using (var dst = new FileStream(destination, FileMode.Create, FileAccess.Write, FileShare.None))
            {
                src.CopyTo(dst, CopyBufferBytes);
            }
            try { File.SetLastWriteTimeUtc(destination, File.GetLastWriteTimeUtc(source)); } catch { }
        }
    }
}
