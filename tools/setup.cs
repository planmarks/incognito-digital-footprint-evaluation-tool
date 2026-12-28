// Incognito-Setup.exe: one file to download and double-click. It carries the program in itself, unpacks it into a folder that only
// administrators can change, and opens the window of the installer from there (system\setup.ps1). It installs nothing by itself.
//   Incognito-Setup.exe                      asks Windows for administrator rights and opens the installer
//   Incognito-Setup.exe unpack <new folder>  only puts the files there, for those who want to read them first
// tools/release.py builds it, with the C# compiler that is a part of Windows.
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Security.AccessControl;
using System.Security.Principal;
using System.Text.RegularExpressions;
using System.Windows.Forms;

static class Setup
{
    const string Yes = "Nothing was changed. Incognito needs your Yes once, to set up its services and the walls around your details.\n\nOpen the file again to try again.";

    [STAThread]
    static int Main(string[] args)
    {
        Application.EnableVisualStyles();
        try
        {
            if (args.Length == 2 && args[0] == "unpack")
            {
                if (Directory.Exists(args[1]) || File.Exists(args[1])) throw new IOException("Choose a folder that does not exist yet.");
                Directory.CreateDirectory(args[1]);
                Unpack(args[1]);
                return 0;
            }
            var me = WindowsIdentity.GetCurrent();
            // who installs it: an administrator may type their password for somebody else
            var person = args.Length == 1 && Regex.IsMatch(args[0], @"^S-1-[\d-]+\z") ? args[0] : me.User.Value;
            if (!new WindowsPrincipal(me).IsInRole(WindowsBuiltInRole.Administrator)) return AskRights(person);
            return Install(person);
        }
        catch (Exception e)
        {
            Say("It did not work: " + e.Message + "\n\nNothing was changed. Download the file again and try once more.");
            return 1;
        }
    }

    static int AskRights(string person)
    {
        try
        {
            Process.Start(new ProcessStartInfo(Assembly.GetExecutingAssembly().Location, person) { UseShellExecute = true, Verb = "runas" });
            return 0;
        }
        catch (Win32Exception e)
        {
            if (e.NativeErrorCode != 1223) throw;  // 1223: you pressed No
            Say(Yes);
            return 1;
        }
    }

    static int Install(string person)
    {
        var windows = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
        var folder = Path.Combine(windows, @"Temp\incognito-setup-" + Guid.NewGuid().ToString("N"));
        var rights = new DirectorySecurity();
        rights.SetAccessRuleProtection(true, false);  // nothing from the folder above
        foreach (var who in new[] { WellKnownSidType.BuiltinAdministratorsSid, WellKnownSidType.LocalSystemSid })
            rights.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(who, null), FileSystemRights.FullControl,
                InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit, PropagationFlags.None, AccessControlType.Allow));
        rights.SetOwner(new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid, null));
        Directory.CreateDirectory(folder, rights);
        try
        {
            Unpack(folder);
            var system = Environment.GetFolderPath(Environment.SpecialFolder.System);
            var start = new ProcessStartInfo(Path.Combine(system, @"WindowsPowerShell\v1.0\powershell.exe"),
                "-NoProfile -STA -ExecutionPolicy Bypass -File \"" + Path.Combine(folder, @"system\setup.ps1") + "\" install " + person)
            { UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = system };
            using (var p = Process.Start(start)) { p.WaitForExit(); return p.ExitCode; }
        }
        finally
        {
            try { Directory.Delete(folder, true); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
    }

    static void Unpack(string folder)
    {
        using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("incognito.zip"))
        using (var zip = new ZipArchive(s))
            zip.ExtractToDirectory(folder);
    }

    static void Say(string text) { MessageBox.Show(text, "Incognito", MessageBoxButtons.OK, MessageBoxIcon.Information); }
}
