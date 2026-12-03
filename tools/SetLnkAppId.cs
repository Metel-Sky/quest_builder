using System;
using System.Runtime.InteropServices;
using System.Runtime.InteropServices.ComTypes;

class SetLnkAppId {
  [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
  interface IPropertyStore {
    uint GetCount(out uint cProps);
    uint GetAt(uint iProp, out PropertyKey pkey);
    uint GetValue(ref PropertyKey key, out PropVariant pv);
    uint SetValue(ref PropertyKey key, ref PropVariant pv);
    uint Commit();
  }

  [StructLayout(LayoutKind.Sequential, Pack = 4)]
  struct PropertyKey {
    public Guid fmtid;
    public uint pid;
    public PropertyKey(Guid f, uint p) { fmtid = f; pid = p; }
  }

  [StructLayout(LayoutKind.Sequential)]
  struct PropVariant {
    public ushort vt;
    public ushort wReserved1, wReserved2, wReserved3;
    public IntPtr p;
    public int p2;
    public static PropVariant FromString(string s) {
      var pv = new PropVariant();
      pv.vt = 31; // VT_LPWSTR
      pv.p = Marshal.StringToCoTaskMemUni(s);
      return pv;
    }
    public void Clear() {
      PropVariantClear(ref this);
    }
  }

  [DllImport("ole32.dll")]
  static extern int PropVariantClear(ref PropVariant pvar);

  [DllImport("shell32.dll", CharSet = CharSet.Unicode, PreserveSig = false)]
  static extern void SHGetPropertyStoreFromParsingName(
    string pszPath, IntPtr zero, uint flags, ref Guid riid, out IPropertyStore ppv);

  // GPS_READWRITE = 2
  const uint GPS_READWRITE = 2;

  static readonly Guid PKEY_AppUserModel_ID_Fmt = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");
  const uint PID_AppUserModel_ID = 5;
  const uint PID_RelaunchCommand = 2;
  const uint PID_RelaunchIconResource = 3;
  const uint PID_RelaunchDisplayNameResource = 4;

  static void Main(string[] args) {
    if (args.Length < 3) {
      Console.Error.WriteLine("Usage: SetLnkAppId <lnk> <AppUserModelID> <relaunchCommand> [iconResource] [displayName]");
      Environment.Exit(1);
    }
    string lnk = args[0];
    string appId = args[1];
    string relaunch = args[2];
    string icon = args.Length > 3 ? args[3] : null;
    string display = args.Length > 4 ? args[4] : null;

    Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
    IPropertyStore store;
    SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, GPS_READWRITE, ref iid, out store);

    Set(store, PID_AppUserModel_ID, appId);
    Set(store, PID_RelaunchCommand, relaunch);
    if (!string.IsNullOrEmpty(icon)) Set(store, PID_RelaunchIconResource, icon);
    if (!string.IsNullOrEmpty(display)) Set(store, PID_RelaunchDisplayNameResource, display);
    store.Commit();
    Marshal.ReleaseComObject(store);
    Console.WriteLine("OK " + lnk);
  }

  static void Set(IPropertyStore store, uint pid, string value) {
    var key = new PropertyKey(PKEY_AppUserModel_ID_Fmt, pid);
    var pv = PropVariant.FromString(value);
    store.SetValue(ref key, ref pv);
    pv.Clear();
  }
}
