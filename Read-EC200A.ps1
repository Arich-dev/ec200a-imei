param([Parameter(Mandatory=$true)][string]$SdkDir,[switch]$Listen)
$ErrorActionPreference='Stop'
if([IntPtr]::Size -ne 4){throw 'Use 32-bit Windows PowerShell.'}
$SdkDir=(Resolve-Path -LiteralPath $SdkDir).Path
$hashes=@{
 'IFL_SWD.dll'='0791A091F01B39FA46D9824AD7F46D19F9212CDE8080FE57CC86197A272D32E0'
 'WtptpDownLoad.dll'='C3020B108DA4D6B9B2436B9FC60D1418B236F3A81EE5BAE316F618F63912DE55'
}
foreach($file in $hashes.Keys){
 if((Get-FileHash -LiteralPath (Join-Path $SdkDir $file)).Hash -ne $hashes[$file]){throw "Unexpected DLL: $file"}
}
$stage=Join-Path $env:TEMP ('EC200A-'+[guid]::NewGuid().ToString('N'))
if($stage -match '[^ -~]'){throw 'Use an ASCII TEMP path.'}
New-Item -ItemType Directory -Path $stage | Out-Null
$dump=Join-Path $stage 'EC200A.bin'
(Get-Content -LiteralPath (Join-Path $PSScriptRoot 'UploadCfg.template') -Raw).Replace('@OUTPUT@',$dump) |
 Set-Content -LiteralPath (Join-Path $stage 'UploadCfg.txt') -Encoding Ascii
Write-Output "Working directory: $stage"
Set-Location $stage
[Environment]::CurrentDirectory=$stage
$source = @"
using System;
using System.Runtime.InteropServices;
public static class Sdk {
 const string path = @"$SdkDir\";
 const CallingConvention cc = CallingConvention.Cdecl;
 [DllImport(path+"IFL_SWD.dll",CallingConvention=cc)]
 public static extern IntPtr MallocInstanceParams();
 [DllImport(path+"IFL_SWD.dll",CallingConvention=cc,CharSet=CharSet.Unicode,ExactSpelling=true)]
 [return:MarshalAs(UnmanagedType.I1)]
 public static extern bool PrepareUpload(IntPtr instance,string file);
 [DllImport(path+"IFL_SWD.dll",CallingConvention=cc)]
 [return:MarshalAs(UnmanagedType.I1)]
 public static extern bool FreeInstanceParams(IntPtr instance);
 [DllImport(path+"WtptpDownLoad.dll",CallingConvention=cc)]
 public static extern int InitializeBL(IntPtr instance);
 [DllImport(path+"WtptpDownLoad.dll",CallingConvention=cc)]
 public static extern int TerminateBL();
 [DllImport(path+"WtptpDownLoad.dll",CallingConvention=cc,CharSet=CharSet.Unicode,ExactSpelling=true)]
 public static extern int SetWtptpLogPath(string file);
 [UnmanagedFunctionPointer(CallingConvention.StdCall)]
 public delegate void Notify(IntPtr user,IntPtr code,IntPtr msg);
 public static readonly Notify callback = Report;
 public static volatile bool done;
 static void Report(IntPtr user,IntPtr code,IntPtr msg) {
  if(msg==IntPtr.Zero) return;
  int percent=Marshal.ReadInt32(msg,8);
  string text=Marshal.PtrToStringUni(IntPtr.Add(msg,12),1024).Split('\0')[0];
  if(text!="Uploading") Console.WriteLine("event {0} percent {1} {2}",code,percent,text);
  if(text.IndexOf("Upload Successfully",StringComparison.OrdinalIgnoreCase)>=0 ||
     text.IndexOf("Upload Failed",StringComparison.OrdinalIgnoreCase)>=0) done=true;
 }
 public static void Verify(IntPtr instance) {
  if(Marshal.ReadInt32(instance,48)!=2 || Marshal.ReadInt32(instance,56)!=1 ||
     Marshal.ReadInt32(instance,60)!=0 || Marshal.ReadInt32(instance,88)==0)
    throw new Exception("Invalid upload mode");
  for(int i=4;i<=24;i+=4) if(Marshal.ReadInt32(instance,i)!=0) throw new Exception("Unexpected image");
  IntPtr list=Marshal.ReadIntPtr(instance,0);
  if(list!=IntPtr.Zero && Marshal.ReadInt32(list,4)!=0) throw new Exception("Image list not empty");
  IntPtr areas=Marshal.ReadIntPtr(instance,88);
  if(Marshal.ReadInt32(areas,4)!=1) throw new Exception("Unexpected area count");
  IntPtr head=Marshal.ReadIntPtr(areas,0);
  IntPtr node=Marshal.ReadIntPtr(head,0);
  IntPtr spec=Marshal.ReadIntPtr(node,8);
  byte[] header=new byte[16];
  Marshal.Copy(spec,header,0,16);
  Console.WriteLine("Area "+BitConverter.ToString(header));
  if(header[0]!=0 || header[1]!=27 || header[2]!=0 || BitConverter.ToInt32(header,4)!=0 ||
     BitConverter.ToInt32(header,8)!=16777216 || (header[12] & 3)!=0 || header[13]!=0 || header[14]!=0 || header[15]!=0)
    throw new Exception("Unexpected area");
  Marshal.WriteIntPtr(instance,28,Marshal.GetFunctionPointerForDelegate(callback));
  Marshal.WriteIntPtr(instance,32,instance);
 }
}
"@
Add-Type -TypeDefinition $source
$instance=[Sdk]::MallocInstanceParams()
if($instance -eq [IntPtr]::Zero){throw 'Allocation failed'}
$started=$false
try {
 [Runtime.InteropServices.Marshal]::WriteInt32($instance,56,1)
 if(![Sdk]::PrepareUpload($instance,(Join-Path $stage 'UploadCfg.txt'))){throw 'Invalid upload parameters'}
 [Sdk]::Verify($instance)
 if($Listen){
  if(Test-Path (Join-Path $stage 'EC200A.bin')){throw 'Output already exists'}
  [void][Sdk]::SetWtptpLogPath($stage)
  if([Sdk]::InitializeBL($instance) -eq 0){throw 'InitializeBL failed'}
  $started=$true
  Write-Output 'Listening for WTPTP'
  $end=[DateTime]::UtcNow.AddMinutes(3)
  while([DateTime]::UtcNow -lt $end -and ![Sdk]::done){Start-Sleep -Milliseconds 250}
  Start-Sleep -Seconds 2
 }
} finally {
 if($started){[void][Sdk]::TerminateBL()}
 [void][Sdk]::FreeInstanceParams($instance)
}

if($Listen){
 if(!(Test-Path -LiteralPath $dump) -or (Get-Item -LiteralPath $dump).Length -ne 16777216){throw 'Incomplete read.'}
 if(!(Get-ChildItem -Filter 'PCI*.log' | Select-String -SimpleMatch 'Upload procedure finished')){throw 'Missing completion message.'}
 Get-FileHash -LiteralPath $dump
}
