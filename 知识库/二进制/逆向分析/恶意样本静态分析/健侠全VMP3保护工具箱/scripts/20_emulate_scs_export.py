# -*- coding: utf-8 -*-
"""
20_emulate_scs_export.py - Isolated offline Unicorn emulation of unpacked scs_full_oep.dll:
1. Maps unpacked scs_full_oep.dll at 0x10000000 and installs all 9,203 stub addresses from
   scs_full_oep.dll.stubs.txt with real Heap/TLS/CRT/String Win32 emulation.
2. Executes _DllMainCRTStartup(0x10000000, DLL_PROCESS_ATTACH=1, 0) at 0x1005BBE5 to
   initialize VC6 CRT and E-Language krnln runtime (bypassing VMP1 anti-VM packer stub).
3. Calls exported function scs(const char*) at 0x100013EE with multiple test inputs,
   tracing reads of the .rdata keys (0x1007C2EC 'p6sYF3QcKXHe6pA' and 0x1007C30C 'aj7OFTk4...'),
   all krnln/Win32 calls, and exact returned strings.
Zero host OS execution — 100% isolated in Unicorn CPU emulator memory.
"""
import os
import struct
import sys
import time
import pefile
from unicorn import (
    Uc, UC_ARCH_X86, UC_MODE_32,
    UC_HOOK_CODE, UC_HOOK_MEM_READ, UC_HOOK_MEM_UNMAPPED, UC_HOOK_INTR,
    UC_PROT_ALL,
)
from unicorn.x86_const import (
    UC_X86_REG_EAX, UC_X86_REG_EBX, UC_X86_REG_ECX, UC_X86_REG_EDX,
    UC_X86_REG_ESI, UC_X86_REG_EDI, UC_X86_REG_EBP, UC_X86_REG_ESP,
    UC_X86_REG_EIP, UC_X86_REG_EFLAGS, UC_X86_REG_CS, UC_X86_REG_DS,
    UC_X86_REG_ES, UC_X86_REG_FS, UC_X86_REG_GS, UC_X86_REG_SS,
    UC_X86_REG_GDTR,
)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

UNPACKED_DLL = r"T:\病毒分析\sample1\unpacked\scs_full_oep.dll"
STUBS_TXT = r"T:\病毒分析\sample1\unpacked\scs_full_oep.dll.stubs.txt"
IMAGE_BASE = 0x10000000
DLLMAIN_OEP = 0x1005BBE5
SCS_EXPORT = 0x100013EE
RET_SENTINEL = 0x7FFF0000


def align_up(v, a=0x1000):
    return (v + a - 1) & ~(a - 1)


def make_gdt_entry(base, limit, access, flags):
    e = (limit & 0xFFFF)
    e |= (base & 0xFFFFFF) << 16
    e |= (access & 0xFF) << 40
    e |= ((limit >> 16) & 0xF) << 48
    e |= (flags & 0xF) << 52
    e |= ((base >> 24) & 0xFF) << 56
    return struct.pack("<Q", e)


def read_cstr(mu, addr, maxlen=512):
    if not addr or addr < 0x10000:
        return ""
    try:
        b = bytes(mu.mem_read(addr, maxlen))
        nul = b.find(b"\x00")
        if nul >= 0:
            b = b[:nul]
        return b.decode("gbk", errors="replace")
    except Exception:
        return f"<unreadable@0x{addr:08X}>"


def main():
    t0 = time.time()
    pe = pefile.PE(UNPACKED_DLL, fast_load=True)
    img_size = align_up(pe.OPTIONAL_HEADER.SizeOfImage, 0x10000)

    # Load stub table
    stubs = {}
    min_stub, max_stub = 0xFFFFFFFF, 0
    with open(STUBS_TXT, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            a_str, name = line.split("\t", 1)
            addr = int(a_str, 16)
            stubs[addr] = name
            if addr < min_stub:
                min_stub = addr
            if addr > max_stub:
                max_stub = addr
    print(f"[*] Loaded {len(stubs)} stub entries (0x{min_stub:08X}..0x{max_stub:08X})")

    mu = Uc(UC_ARCH_X86, UC_MODE_32)

    # Map image
    mu.mem_map(IMAGE_BASE, img_size, UC_PROT_ALL)
    raw = open(UNPACKED_DLL, "rb").read()
    mu.mem_write(IMAGE_BASE, raw[:pe.OPTIONAL_HEADER.SizeOfHeaders])
    for s in pe.sections:
        vaddr = IMAGE_BASE + s.VirtualAddress
        data = raw[s.PointerToRawData:s.PointerToRawData + s.SizeOfRawData]
        if data:
            mu.mem_write(vaddr, data)

    # Map stub region with NOPs
    stub_base = min_stub & ~0xFFFF
    stub_size = align_up((max_stub - stub_base) + 0x10000, 0x10000)
    mu.mem_map(stub_base, stub_size, UC_PROT_ALL)
    mu.mem_write(stub_base, b"\x90" * stub_size)

    # Map sentinel, GDT, TEB/PEB, stack, heap
    mu.mem_map(RET_SENTINEL, 0x1000, UC_PROT_ALL)
    mu.mem_write(RET_SENTINEL, b"\x90" * 0x100)

    GDT_ADDR = 0x00010000
    TEB_ADDR = 0x00020000
    PEB_ADDR = 0x00022000
    STACK_BASE = 0x00200000
    STACK_SIZE = 0x00200000
    HEAP_BASE = 0x20000000
    HEAP_SIZE = 0x04000000  # 64 MB
    mu.mem_map(GDT_ADDR, 0x1000, UC_PROT_ALL)
    mu.mem_map(TEB_ADDR, 0x10000, UC_PROT_ALL)
    mu.mem_map(STACK_BASE, STACK_SIZE, UC_PROT_ALL)
    mu.mem_map(HEAP_BASE, HEAP_SIZE, UC_PROT_ALL)

    gdt = bytearray(0x100)
    gdt[0x08:0x10] = make_gdt_entry(0, 0xFFFFF, 0x9A, 0xC)
    gdt[0x10:0x18] = make_gdt_entry(0, 0xFFFFF, 0x92, 0xC)
    gdt[0x18:0x20] = make_gdt_entry(TEB_ADDR, 0xFFF, 0x92, 0x4)
    mu.mem_write(GDT_ADDR, bytes(gdt))
    mu.reg_write(UC_X86_REG_GDTR, (0, GDT_ADDR, 0x40, 0))
    mu.reg_write(UC_X86_REG_CS, 0x08)
    mu.reg_write(UC_X86_REG_DS, 0x10)
    mu.reg_write(UC_X86_REG_ES, 0x10)
    mu.reg_write(UC_X86_REG_SS, 0x10)
    mu.reg_write(UC_X86_REG_FS, 0x18)
    mu.reg_write(UC_X86_REG_GS, 0x10)

    mu.mem_write(TEB_ADDR + 0x00, struct.pack("<I", 0xFFFFFFFF))
    mu.mem_write(TEB_ADDR + 0x04, struct.pack("<I", STACK_BASE + STACK_SIZE))
    mu.mem_write(TEB_ADDR + 0x08, struct.pack("<I", STACK_BASE))
    mu.mem_write(TEB_ADDR + 0x18, struct.pack("<I", TEB_ADDR))
    mu.mem_write(TEB_ADDR + 0x20, struct.pack("<I", 0x1234))
    mu.mem_write(TEB_ADDR + 0x24, struct.pack("<I", 0x5678))
    mu.mem_write(TEB_ADDR + 0x30, struct.pack("<I", PEB_ADDR))
    mu.mem_write(PEB_ADDR + 0x08, struct.pack("<I", IMAGE_BASE))
    mu.mem_write(PEB_ADDR + 0x18, struct.pack("<I", HEAP_BASE))

    # Environment & cmdline strings in heap
    heap_ptr = [HEAP_BASE + 0x10000]
    alloc_sizes = {}
    tls_slots = {}
    next_tls = [0]
    last_err = [0]

    def h_alloc(size, zero=False):
        sz = max(16, align_up(size, 16))
        p = heap_ptr[0]
        heap_ptr[0] += sz
        if zero:
            mu.mem_write(p, b"\x00" * sz)
        alloc_sizes[p] = size
        return p

    cmdline_a = h_alloc(64, True)
    mu.mem_write(cmdline_a, b"scs.dll\x00")
    cmdline_w = h_alloc(128, True)
    mu.mem_write(cmdline_w, "scs.dll".encode("utf-16le") + b"\x00\x00")
    env_a = h_alloc(64, True)
    mu.mem_write(env_a, b"PATH=C:\\Windows\\System32\x00\x00")
    env_w = h_alloc(128, True)
    mu.mem_write(env_w, "PATH=C:\\Windows\\System32\x00\x00".encode("utf-16le"))

    api_log = []
    trace_apis = [False]
    key_reads = []

    def ret_stdcall(nargs, retval):
        esp = mu.reg_read(UC_X86_REG_ESP)
        ret_addr = struct.unpack("<I", mu.mem_read(esp, 4))[0]
        mu.reg_write(UC_X86_REG_EAX, retval & 0xFFFFFFFF)
        mu.reg_write(UC_X86_REG_ESP, esp + 4 + nargs * 4)
        mu.reg_write(UC_X86_REG_EIP, ret_addr)

    def read_args(n):
        esp = mu.reg_read(UC_X86_REG_ESP)
        if n == 0:
            return []
        return list(struct.unpack("<" + "I" * n, mu.mem_read(esp + 4, 4 * n)))

    STDCALL_NARGS = {
        "GetVersion": 0, "GetVersionExA": 1, "GetCommandLineA": 0, "GetCommandLineW": 0,
        "GetStartupInfoA": 1, "GetStartupInfoW": 1, "GetEnvironmentStrings": 0,
        "GetEnvironmentStringsW": 0, "FreeEnvironmentStringsA": 1, "FreeEnvironmentStringsW": 1,
        "GetModuleHandleA": 1, "GetModuleHandleW": 1, "GetModuleFileNameA": 3, "GetModuleFileNameW": 3,
        "GetProcAddress": 2, "LoadLibraryA": 1, "LoadLibraryW": 1, "FreeLibrary": 1,
        "GetStdHandle": 1, "GetFileType": 1, "SetHandleCount": 1, "GetACP": 0, "GetOEMCP": 0,
        "GetCPInfo": 2, "MultiByteToWideChar": 6, "WideCharToMultiByte": 8,
        "LCMapStringA": 6, "LCMapStringW": 6, "GetStringTypeA": 5, "GetStringTypeW": 4,
        "HeapCreate": 3, "HeapDestroy": 1, "HeapAlloc": 3, "HeapReAlloc": 4, "HeapFree": 3, "HeapSize": 3,
        "GetProcessHeap": 0, "VirtualAlloc": 4, "VirtualFree": 3, "VirtualProtect": 4,
        "LocalAlloc": 2, "LocalReAlloc": 3, "LocalSize": 1, "LocalFree": 1, "LocalLock": 1, "LocalUnlock": 1,
        "GlobalAlloc": 2, "GlobalReAlloc": 3, "GlobalSize": 1, "GlobalFree": 1, "GlobalLock": 1, "GlobalUnlock": 1,
        "TlsAlloc": 0, "TlsFree": 1, "TlsGetValue": 1, "TlsSetValue": 2,
        "InitializeCriticalSection": 1, "InitializeCriticalSectionAndSpinCount": 2,
        "EnterCriticalSection": 1, "LeaveCriticalSection": 1, "DeleteCriticalSection": 1,
        "GetCurrentThreadId": 0, "GetCurrentProcessId": 0, "GetCurrentProcess": 0, "GetCurrentThread": 0,
        "GetLastError": 0, "SetLastError": 1, "GetTickCount": 0, "QueryPerformanceCounter": 1,
        "GetSystemTimeAsFileTime": 1, "GetLocalTime": 1, "GetSystemTime": 1,
        "IsProcessorFeaturePresent": 1, "InterlockedIncrement": 1, "InterlockedDecrement": 1,
        "InterlockedExchange": 2, "SetUnhandledExceptionFilter": 1, "UnhandledExceptionFilter": 1,
        "RtlUnwind": 4, "RtlAllocateHeap": 3, "RtlFreeHeap": 3, "RtlReAllocateHeap": 4,
        "RtlSizeHeap": 3, "RtlEnterCriticalSection": 1, "RtlLeaveCriticalSection": 1,
        "lstrlenA": 1, "lstrcpyA": 2, "lstrcatA": 2, "lstrcmpA": 2, "lstrcmpiA": 2,
        "IsBadReadPtr": 2, "IsBadWritePtr": 2, "IsBadCodePtr": 1,
        "GetLocaleInfoA": 4, "GetLocaleInfoW": 4, "GetUserDefaultLCID": 0,
        "SetFilePointer": 4, "WriteFile": 5, "CloseHandle": 1, "FlushFileBuffers": 1,
        "EncodePointer": 1, "DecodePointer": 1, "FlsAlloc": 1, "FlsGetValue": 1, "FlsSetValue": 2, "FlsFree": 1,
        "InitializeSListHead": 1, "GetSystemInfo": 1, "GetTimeZoneInformation": 1,
        "CoInitialize": 1, "CoUninitialize": 0, "OleInitialize": 1, "OleUninitialize": 0,
        "InitCommonControls": 0, "InitCommonControlsEx": 1,
        "RegisterWindowMessageA": 1, "GetSysColor": 1, "GetSystemMetrics": 1,
        "GetStockObject": 1, "GetDC": 1, "ReleaseDC": 2, "GetDeviceCaps": 2,
        "CreateCompatibleDC": 1, "DeleteDC": 1, "SelectObject": 2, "DeleteObject": 1,
        "GetCursorPos": 1, "GetDesktopWindow": 0, "GetWindowRect": 2, "GetClientRect": 2,
        "GetKeyboardLayout": 1, "GetKeyState": 1, "GetAsyncKeyState": 1,
        "LoadCursorA": 2, "LoadIconA": 2, "RegisterClassA": 1, "RegisterClassExA": 1,
        "CreateWindowExA": 12, "DestroyWindow": 1, "ShowWindow": 2, "UpdateWindow": 1,
        "DefWindowProcA": 4, "GetWindowLongA": 2, "SetWindowLongA": 3,
        "GetClassInfoA": 3, "GetClassInfoExA": 3, "UnregisterClassA": 2,
        "SetTimer": 4, "KillTimer": 2, "PeekMessageA": 5, "GetMessageA": 4,
        "TranslateMessage": 1, "DispatchMessageA": 1, "PostQuitMessage": 1,
        "SendMessageA": 4, "PostMessageA": 4, "GetParent": 1, "GetDlgItem": 2,
        "EnableWindow": 2, "IsWindow": 1, "IsWindowVisible": 1, "SetWindowPos": 7,
        "GetActiveWindow": 0, "GetForegroundWindow": 0, "GetFocus": 0, "SetFocus": 1,
        "MessageBoxA": 4, "MessageBoxW": 4, "ExitProcess": 1, "TerminateProcess": 2,
        "RtlMoveMemory": 3, "RtlZeroMemory": 2, "RtlFillMemory": 3,
        "GetThreadLocale": 0, "GetSystemDefaultLCID": 0, "GetUserDefaultUILanguage": 0,
        "InitializeCriticalSectionEx": 3, "Sleep": 1, "GetModuleFileNameW": 3,
        "FindFirstFileA": 2, "FindNextFileA": 2, "FindClose": 1,
        "CreateFileA": 7, "ReadFile": 5, "GetFileSize": 2, "GetFileAttributesA": 1,
        "GetCurrentDirectoryA": 2, "GetTempPathA": 2, "GetWindowsDirectoryA": 2, "GetSystemDirectoryA": 2,
        "RegOpenKeyExA": 5, "RegQueryValueExA": 6, "RegCloseKey": 1,
        "CryptAcquireContextA": 5, "CryptCreateHash": 5, "CryptHashData": 4,
        "CryptGetHashParam": 5, "CryptDestroyHash": 1, "CryptReleaseContext": 2,
        "CryptGenRandom": 3, "CryptStringToBinaryA": 7, "CryptBinaryToStringA": 5,
        "CreateEventA": 4, "CreateEventW": 4, "OpenEventA": 3, "SetEvent": 1, "ResetEvent": 1,
        "CreateMutexA": 3, "CreateMutexW": 3, "ReleaseMutex": 1, "WaitForSingleObject": 2,
        "WaitForMultipleObjects": 4, "CreateSemaphoreA": 4, "ReleaseSemaphore": 3,
        "FindResourceA": 3, "FindResourceW": 3, "LoadResource": 2, "LockResource": 1, "SizeofResource": 2,
        "SetErrorMode": 1, "GetModuleHandleExA": 3, "GetModuleHandleExW": 3,
        "lstrcpynA": 3, "lstrlenW": 1, "lstrcpyW": 2, "lstrcatW": 2, "lstrcmpW": 2, "lstrcmpiW": 2,
        "GetPrivateProfileStringA": 6, "GetPrivateProfileIntA": 4,
        "GetProfileIntA": 3, "GetProfileStringA": 5,
        "GetObjectA": 3, "CreateFontIndirectA": 1, "CreateSolidBrush": 1, "CreatePen": 3,
        "GetTextMetricsA": 2, "GetSystemPaletteEntries": 4, "RealizePalette": 1,
        "CharNextA": 1, "CharPrevA": 2, "CharUpperA": 1, "CharLowerA": 1,
        "IsDBCSLeadByte": 1, "IsDBCSLeadByteEx": 2,
        "SystemParametersInfoA": 4, "GetDoubleClickTime": 0, "GetCaretBlinkTime": 0,
        "CreateThread": 6, "ResumeThread": 1, "SuspendThread": 1, "GetExitCodeThread": 2,
        "GetDateFormatA": 6, "GetTimeFormatA": 6, "GetNumberFormatA": 6,
        "RegisterClipboardFormatA": 1, "RegisterClipboardFormatW": 1,
        "GlobalAddAtomA": 1, "GlobalFindAtomA": 1, "GlobalDeleteAtom": 1,
        "AddAtomA": 1, "FindAtomA": 1, "DeleteAtom": 1,
        "GetPropA": 2, "SetPropA": 3, "RemovePropA": 2,
        "GetSysColorBrush": 1, "LoadBitmapA": 2, "LoadStringA": 4,
        "SetWindowsHookExA": 4, "UnhookWindowsHookEx": 1, "CallNextHookEx": 4,
        "GetClassLongA": 2, "SetClassLongA": 3, "GetWindowThreadProcessId": 2,
        "GetVersionExW": 1, "VerifyVersionInfoA": 3, "VerSetConditionMask": 4,
        "DisableThreadLibraryCalls": 1, "OutputDebugStringA": 1, "OutputDebugStringW": 1,
        "GetProcessVersion": 1, "GetMenuCheckMarkDimensions": 0, "GetScrollPos": 2,
        "LoadLibraryExA": 3, "LoadLibraryExW": 3, "GetModuleHandleExA": 3,
        "OleFlushClipboard": 0, "CoRegisterMessageFilter": 2,
        "GetCurrentObject": 2, "GetObjectType": 1, "CreateBitmap": 5, "CreatePatternBrush": 1,
        "SetBkMode": 2, "SetTextColor": 2, "SetBkColor": 2, "UnrealizeObject": 1,
        "FormatMessageA": 7, "FormatMessageW": 7, "GetFullPathNameA": 4, "GetShortPathNameA": 3,
        "lstrcpyA": 2, "lstrcatA": 2, "lstrcmpA": 2, "lstrcmpiA": 2,
        "GetProcessWindowStation": 0, "GetUserObjectInformationA": 5, "GetUserObjectInformationW": 5,
        "GetLastActivePopup": 1,
    }

    def hook_code(uc, address, size, user_data):
        if address == RET_SENTINEL:
            uc.emu_stop()
            return
        if address not in stubs:
            return
        full_name = stubs[address]
        dll, fn = full_name.split("!", 1)
        if trace_apis[0]:
            api_log.append(full_name)

        if fn in ("HeapCreate", "GetProcessHeap"):
            ret_stdcall(STDCALL_NARGS[fn], HEAP_BASE)
        elif fn in ("HeapAlloc", "RtlAllocateHeap"):
            h, flags, sz = read_args(3)
            p = h_alloc(sz, zero=bool(flags & 8))
            ret_stdcall(3, p)
        elif fn in ("HeapReAlloc", "RtlReAllocateHeap"):
            h, flags, ptr, sz = read_args(4)
            new_p = h_alloc(sz, zero=bool(flags & 8))
            if ptr in alloc_sizes:
                old_sz = min(alloc_sizes[ptr], sz)
                uc.mem_write(new_p, bytes(uc.mem_read(ptr, old_sz)))
            ret_stdcall(4, new_p)
        elif fn in ("HeapFree", "RtlFreeHeap"):
            ret_stdcall(3, 1)
        elif fn in ("HeapSize", "RtlSizeHeap"):
            h, flags, ptr = read_args(3)
            ret_stdcall(3, alloc_sizes.get(ptr, 0))
        elif fn == "VirtualAlloc":
            addr_p, sz, alloc_t, prot = read_args(4)
            p = h_alloc(align_up(sz, 0x1000), zero=True)
            ret_stdcall(4, p)
        elif fn == "VirtualFree":
            ret_stdcall(3, 1)
        elif fn == "VirtualProtect":
            addr_p, sz, prot, old_p = read_args(4)
            if old_p:
                uc.mem_write(old_p, struct.pack("<I", 0x40))
            ret_stdcall(4, 1)
        elif fn in ("LocalAlloc", "GlobalAlloc"):
            flags, sz = read_args(2)
            p = h_alloc(sz, zero=bool(flags & 0x40))
            ret_stdcall(2, p)
        elif fn in ("LocalReAlloc", "GlobalReAlloc"):
            ptr, sz, flags = read_args(3)
            new_p = h_alloc(sz, zero=bool(flags & 0x40))
            if ptr in alloc_sizes:
                old_sz = min(alloc_sizes[ptr], sz)
                uc.mem_write(new_p, bytes(uc.mem_read(ptr, old_sz)))
            ret_stdcall(3, new_p)
        elif fn in ("LocalSize", "GlobalSize"):
            ptr, = read_args(1)
            ret_stdcall(1, alloc_sizes.get(ptr, 0))
        elif fn in ("GlobalLock", "LocalLock"):
            h, = read_args(1)
            ret_stdcall(1, h)
        elif fn in ("GlobalUnlock", "GlobalFree", "LocalUnlock", "LocalFree"):
            ret_stdcall(1, 0)
        elif fn == "TlsAlloc" or fn == "FlsAlloc":
            idx = next_tls[0]
            next_tls[0] += 1
            tls_slots[idx] = 0
            if trace_apis[0]:
                api_log.append(f"  {fn}() -> {idx}")
            ret_stdcall(0 if fn == "TlsAlloc" else 1, idx)
        elif fn == "TlsGetValue" or fn == "FlsGetValue":
            idx, = read_args(1)
            val = tls_slots.get(idx, 0)
            if trace_apis[0] and val == 0:
                ret_a = struct.unpack("<I", uc.mem_read(uc.reg_read(UC_X86_REG_ESP), 4))[0]
                api_log.append(f"  {fn}({idx}) -> 0 (ret=0x{ret_a:08X})")
            ret_stdcall(1, val)
        elif fn == "TlsSetValue" or fn == "FlsSetValue":
            idx, val = read_args(2)
            tls_slots[idx] = val
            if trace_apis[0]:
                api_log.append(f"  {fn}({idx}, 0x{val:08X})")
            ret_stdcall(2, 1)
        elif fn == "TlsFree" or fn == "FlsFree":
            ret_stdcall(1, 1)
        elif fn == "GetVersion":
            ret_stdcall(0, 0x23F00206)  # Win 6.2
        elif fn == "GetVersionExA":
            p, = read_args(1)
            if p:
                uc.mem_write(p + 4, struct.pack("<IIII", 6, 2, 9200, 2))
            ret_stdcall(1, 1)
        elif fn == "GetCommandLineA":
            ret_stdcall(0, cmdline_a)
        elif fn == "GetCommandLineW":
            ret_stdcall(0, cmdline_w)
        elif fn in ("GetEnvironmentStrings", "GetEnvironmentStringsA"):
            ret_stdcall(0, env_a)
        elif fn == "GetEnvironmentStringsW":
            ret_stdcall(0, env_w)
        elif fn in ("FreeEnvironmentStringsA", "FreeEnvironmentStringsW"):
            ret_stdcall(1, 1)
        elif fn in ("GetStartupInfoA", "GetStartupInfoW"):
            p, = read_args(1)
            if p:
                uc.mem_write(p, b"\x00" * 68)
                uc.mem_write(p, struct.pack("<I", 68))
            ret_stdcall(1, 0)
        elif fn == "GetModuleHandleA":
            nm_p, = read_args(1)
            if nm_p == 0:
                ret_stdcall(1, IMAGE_BASE)
            else:
                nm = read_cstr(uc, nm_p).lower()
                ret_stdcall(1, 0x60000000 if "kernel32" in nm or "ntdll" in nm else IMAGE_BASE)
        elif fn == "GetModuleHandleW":
            nm_p, = read_args(1)
            ret_stdcall(1, IMAGE_BASE if nm_p == 0 else 0x60000000)
        elif fn == "GetModuleFileNameA":
            h, buf, sz = read_args(3)
            s = b"T:\\sample1\\scs.dll\x00"
            uc.mem_write(buf, s[:sz])
            ret_stdcall(3, len(s) - 1)
        elif fn == "GetProcAddress":
            h, nm_p = read_args(2)
            if nm_p > 0xFFFF:
                nm = read_cstr(uc, nm_p)
                found = 0
                for sa, sname in stubs.items():
                    if sname.endswith("!" + nm):
                        found = sa
                        break
                if trace_apis[0]:
                    api_log.append(f"  GetProcAddress({nm!r}) -> 0x{found:08X}")
                ret_stdcall(2, found)
            else:
                ret_stdcall(2, 0)
        elif fn == "GetACP" or fn == "GetOEMCP":
            ret_stdcall(0, 936)  # GBK
        elif fn == "GetCPInfo":
            cp, p = read_args(2)
            if p:
                uc.mem_write(p, struct.pack("<I", 2) + b"?\x00" + b"\x81\xFE\x00" + b"\x00" * 11)
            ret_stdcall(2, 1)
        elif fn == "MultiByteToWideChar":
            cp, flags, mb_p, mb_len, wc_p, wc_len = read_args(6)
            if mb_len == 0xFFFFFFFF:
                raw_s = read_cstr(uc, mb_p, 4096)
                enc = (raw_s + "\x00").encode("utf-16le")
            else:
                raw_b = bytes(uc.mem_read(mb_p, mb_len))
                enc = raw_b.decode("gbk", errors="replace").encode("utf-16le")
            nchars = len(enc) // 2
            if wc_len == 0:
                ret_stdcall(6, nchars)
            else:
                uc.mem_write(wc_p, enc[:wc_len * 2])
                ret_stdcall(6, min(nchars, wc_len))
        elif fn == "WideCharToMultiByte":
            cp, flags, wc_p, wc_len, mb_p, mb_len, def_c, used_p = read_args(8)
            if wc_len == 0xFFFFFFFF:
                buf = bytes(uc.mem_read(wc_p, 4096))
                end = 0
                while end + 1 < len(buf) and not (buf[end] == 0 and buf[end + 1] == 0):
                    end += 2
                raw_s = buf[:end].decode("utf-16le", errors="replace") + "\x00"
            else:
                raw_s = bytes(uc.mem_read(wc_p, wc_len * 2)).decode("utf-16le", errors="replace")
            enc = raw_s.encode("gbk", errors="replace")
            if mb_len == 0:
                ret_stdcall(8, len(enc))
            else:
                uc.mem_write(mb_p, enc[:mb_len])
                ret_stdcall(8, min(len(enc), mb_len))
        elif fn == "GetStringTypeW":
            info_t, src_p, cch, out_p = read_args(4)
            if cch == 0xFFFFFFFF:
                cch = 1
            for i in range(cch):
                ch = struct.unpack("<H", uc.mem_read(src_p + i * 2, 2))[0]
                t = 0
                if 0x20 == ch or 0x09 <= ch <= 0x0D:
                    t |= 0x0008
                if 0x30 <= ch <= 0x39:
                    t |= 0x0004
                if 0x41 <= ch <= 0x5A:
                    t |= 0x0001 | 0x0100
                if 0x61 <= ch <= 0x7A:
                    t |= 0x0002 | 0x0100
                uc.mem_write(out_p + i * 2, struct.pack("<H", t))
            ret_stdcall(4, 1)
        elif fn == "GetStringTypeA":
            lcid, info_t, src_p, cch, out_p = read_args(5)
            for i in range(max(0, cch)):
                uc.mem_write(out_p + i * 2, struct.pack("<H", 0))
            ret_stdcall(5, 1)
        elif fn == "GetFileType":
            ret_stdcall(1, 2)  # FILE_TYPE_CHAR
        elif fn == "GetStdHandle":
            ret_stdcall(1, 0x10)
        elif fn == "SetHandleCount":
            n, = read_args(1)
            ret_stdcall(1, n)
        elif fn == "GetLastError":
            ret_stdcall(0, last_err[0])
        elif fn == "SetLastError":
            e, = read_args(1)
            last_err[0] = e
            ret_stdcall(1, 0)
        elif fn == "GetCurrentThreadId":
            ret_stdcall(0, 0x5678)
        elif fn == "GetCurrentProcessId":
            ret_stdcall(0, 0x1234)
        elif fn == "GetCurrentProcess":
            ret_stdcall(0, 0xFFFFFFFF)
        elif fn == "GetCurrentThread":
            ret_stdcall(0, 0xFFFFFFFE)
        elif fn == "GetTickCount":
            ret_stdcall(0, 1234567)
        elif fn == "QueryPerformanceCounter":
            p, = read_args(1)
            if p:
                uc.mem_write(p, struct.pack("<Q", 123456789))
            ret_stdcall(1, 1)
        elif fn == "GetSystemTimeAsFileTime":
            p, = read_args(1)
            if p:
                uc.mem_write(p, struct.pack("<Q", 0x01DB000000000000))
            ret_stdcall(1, 0)
        elif fn == "InterlockedIncrement":
            p, = read_args(1)
            v = (struct.unpack("<I", uc.mem_read(p, 4))[0] + 1) & 0xFFFFFFFF
            uc.mem_write(p, struct.pack("<I", v))
            ret_stdcall(1, v)
        elif fn == "InterlockedDecrement":
            p, = read_args(1)
            v = (struct.unpack("<I", uc.mem_read(p, 4))[0] - 1) & 0xFFFFFFFF
            uc.mem_write(p, struct.pack("<I", v))
            ret_stdcall(1, v)
        elif fn == "InterlockedExchange":
            p, nv = read_args(2)
            ov = struct.unpack("<I", uc.mem_read(p, 4))[0]
            uc.mem_write(p, struct.pack("<I", nv))
            ret_stdcall(2, ov)
        elif fn == "EncodePointer" or fn == "DecodePointer":
            p, = read_args(1)
            ret_stdcall(1, p)
        elif fn == "lstrlenA":
            p, = read_args(1)
            s = read_cstr(uc, p, 4096)
            ret_stdcall(1, len(s.encode("gbk", errors="replace")))
        elif fn == "lstrcpynA":
            dst, src, n = read_args(3)
            if dst and src and n > 0:
                b = bytes(uc.mem_read(src, min(n, 4096)))
                nul = b.find(b"\x00")
                if nul >= 0:
                    b = b[:nul]
                b = b[:n - 1] + b"\x00"
                uc.mem_write(dst, b)
            ret_stdcall(3, dst)
        elif fn == "lstrcpyA":
            dst, src = read_args(2)
            if dst and src:
                b = bytes(uc.mem_read(src, 4096))
                nul = b.find(b"\x00")
                b = (b[:nul] if nul >= 0 else b) + b"\x00"
                uc.mem_write(dst, b)
            ret_stdcall(2, dst)
        elif fn == "lstrcatA":
            dst, src = read_args(2)
            if dst and src:
                d = bytes(uc.mem_read(dst, 4096))
                dn = d.find(b"\x00")
                d = d[:dn] if dn >= 0 else d
                s = bytes(uc.mem_read(src, 4096))
                sn = s.find(b"\x00")
                s = s[:sn] if sn >= 0 else s
                uc.mem_write(dst, d + s + b"\x00")
            ret_stdcall(2, dst)
        elif fn == "lstrcmpA":
            a, b = read_args(2)
            sa, sb = read_cstr(uc, a), read_cstr(uc, b)
            ret_stdcall(2, 0 if sa == sb else (-1 if sa < sb else 1))
        elif fn == "lstrcmpiA":
            a, b = read_args(2)
            sa, sb = read_cstr(uc, a).lower(), read_cstr(uc, b).lower()
            ret_stdcall(2, 0 if sa == sb else (-1 if sa < sb else 1))
        elif fn in ("LoadLibraryA", "LoadLibraryW", "LoadLibraryExA", "LoadLibraryExW"):
            ret_stdcall(STDCALL_NARGS[fn], 0x60000000)
        elif fn in ("GetDC", "CreateCompatibleDC", "GetStockObject", "GetSysColorBrush", "CreateFontIndirectA", "CreateSolidBrush", "CreatePen", "LoadCursorA", "LoadIconA"):
            ret_stdcall(STDCALL_NARGS[fn], 0x4001)
        elif fn == "GetDeviceCaps":
            ret_stdcall(2, 96)
        elif fn == "RegisterClipboardFormatA" or fn == "RegisterWindowMessageA":
            ret_stdcall(1, 0xC001)
        elif fn == "IsBadReadPtr" or fn == "IsBadWritePtr" or fn == "IsBadCodePtr":
            ret_stdcall(STDCALL_NARGS[fn], 0)
        elif fn == "MessageBoxA":
            h, txt_p, cap_p, t = read_args(4)
            print(f"    [MessageBoxA] cap={read_cstr(uc, cap_p)!r} txt={read_cstr(uc, txt_p)!r}")
            ret_stdcall(4, 1)
        elif fn in ("ExitProcess", "TerminateProcess"):
            print(f"    [{fn}] called! Total APIs={len(api_log)}")
            for x in api_log[150:260]:
                print("     ", x)
            uc.emu_stop()
        elif fn == "GetProcessVersion":
            ret_stdcall(1, 0x00040000)
        elif fn in ("CreateEventA", "CreateEventW", "CreateMutexA", "CreateMutexW", "CreateSemaphoreA"):
            ret_stdcall(STDCALL_NARGS[fn], 0x3001)
        elif fn == "CharNextA":
            p, = read_args(1)
            b = uc.mem_read(p, 1)[0]
            ret_stdcall(1, p if b == 0 else p + (2 if b >= 0x81 else 1))
        elif fn == "IsDBCSLeadByte":
            b, = read_args(1)
            ret_stdcall(1, 1 if 0x81 <= (b & 0xFF) <= 0xFE else 0)
        elif fn in STDCALL_NARGS:
            ret_stdcall(STDCALL_NARGS[fn], 1 if fn.startswith(("Init", "Is", "Enter", "Leave", "Set", "Close", "Flush")) else 0)
        else:
            print(f"    [UNHANDLED API] {full_name} at 0x{address:08X} -> stopping")
            uc.emu_stop()

    def hook_key_read(uc, access, address, size, value, user_data):
        if trace_apis[0]:
            if 0x1007C2E0 <= address <= 0x1007C350:
                eip = uc.reg_read(UC_X86_REG_EIP)
                if len(key_reads) < 80:
                    key_reads.append((eip, address, size, bytes(uc.mem_read(address, size))))

    def hook_unmapped(uc, access, address, size, value, user_data):
        eip = uc.reg_read(UC_X86_REG_EIP)
        print(f"    [UNMAPPED] access={access} addr=0x{address:08X} size={size} at EIP=0x{eip:08X} EAX=0x{uc.reg_read(UC_X86_REG_EAX):08X} EBX=0x{uc.reg_read(UC_X86_REG_EBX):08X} ECX=0x{uc.reg_read(UC_X86_REG_ECX):08X} EDX=0x{uc.reg_read(UC_X86_REG_EDX):08X}")
        return False

    mu.hook_add(UC_HOOK_CODE, hook_code, begin=stub_base, end=stub_base + stub_size)
    mu.hook_add(UC_HOOK_CODE, hook_code, begin=RET_SENTINEL, end=RET_SENTINEL + 0x10)
    mu.hook_add(UC_HOOK_MEM_READ, hook_key_read, begin=0x1007C2E0, end=0x1007C350)
    mu.hook_add(UC_HOOK_MEM_UNMAPPED, hook_unmapped)

    # Step 1a: Call VC9/VC10 _DllMainCRTStartup at 0x100C48C2 (initializes second CRT in .vmp0)
    VC_OEP = 0x100C48C2
    esp = STACK_BASE + STACK_SIZE - 0x2000
    esp -= 16
    mu.mem_write(esp, struct.pack("<IIII", RET_SENTINEL, IMAGE_BASE, 1, 0))
    mu.reg_write(UC_X86_REG_ESP, esp)
    mu.reg_write(UC_X86_REG_EBP, esp + 0x100)
    trace_apis[0] = True
    print(f"[*] Calling VC10 _DllMainCRTStartup(0x{IMAGE_BASE:08X}, 1, 0) at 0x{VC_OEP:08X} ...")
    try:
        mu.emu_start(VC_OEP, RET_SENTINEL, count=5_000_000)
        print(f"[+] VC10 DllMain finished: EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X} EAX={mu.reg_read(UC_X86_REG_EAX)} ({time.time()-t0:.2f}s)")
    except Exception as e:
        print(f"[!] VC10 DllMain exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")
        print(f"    VC10 APIs ({len(api_log)}): {api_log[-25:]}")

    # Step 1b: Call krnln/VC6 _DllMainCRTStartup(IMAGE_BASE, DLL_PROCESS_ATTACH=1, 0)
    api_log.clear()
    esp = STACK_BASE + STACK_SIZE - 0x4000
    esp -= 16
    mu.mem_write(esp, struct.pack("<IIII", RET_SENTINEL, IMAGE_BASE, 1, 0))
    mu.reg_write(UC_X86_REG_ESP, esp)
    mu.reg_write(UC_X86_REG_EBP, esp + 0x100)
    trace_apis[0] = True
    print(f"[*] Calling VC6 _DllMainCRTStartup(0x{IMAGE_BASE:08X}, 1, 0) at 0x{DLLMAIN_OEP:08X} ...")
    try:
        mu.emu_start(DLLMAIN_OEP, RET_SENTINEL, count=5_000_000)
        eax = mu.reg_read(UC_X86_REG_EAX)
        eip = mu.reg_read(UC_X86_REG_EIP)
        print(f"[+] DllMain finished: EIP=0x{eip:08X} EAX={eax} ({time.time()-t0:.2f}s)")
    except Exception as e:
        print(f"[!] DllMain exception: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")
        print(f"    VC6 APIs ({len(api_log)}): {api_log[-25:]}")

    # Step 2: Call scs(const char*) on multiple test inputs!
    test_inputs = [
        b"",
        b"A",
        b"123456",
        b"test",
        b"eaK6uZK6",
        b"p6sYF3QcKXHe6pA",
        b"eaK6uZK6|1250344800|1mN7xo",
        b"0FrW?mho^ii6B=G$eDFj",
    ]
    trace_apis[0] = True
    for inp in test_inputs:
        api_log.clear()
        key_reads.clear()
        in_buf = h_alloc(len(inp) + 16, True)
        mu.mem_write(in_buf, inp + b"\x00")
        esp = STACK_BASE + STACK_SIZE - 0x8000
        esp -= 8
        mu.mem_write(esp, struct.pack("<II", RET_SENTINEL, in_buf))
        mu.reg_write(UC_X86_REG_ESP, esp)
        mu.reg_write(UC_X86_REG_EBP, esp + 0x100)
        t1 = time.time()
        try:
            mu.emu_start(SCS_EXPORT, RET_SENTINEL, count=10_000_000)
            eax = mu.reg_read(UC_X86_REG_EAX)
            eip = mu.reg_read(UC_X86_REG_EIP)
            out_s = read_cstr(mu, eax, 512)
            out_raw = bytes(mu.mem_read(eax, min(64, len(out_s.encode("gbk", errors="replace")) + 1))) if eax >= 0x10000 else b""
            print(f"\n[scs({inp.decode('latin1')!r})] ({time.time()-t1:.2f}s)")
            print(f"  EIP=0x{eip:08X} EAX=0x{eax:08X} -> {out_s!r} (len={len(out_s)})")
            print(f"  APIs called ({len(api_log)}): {api_log[:12]}")
            print(f"  Key .rdata reads ({len(key_reads)}): first 6 = {[(hex(x[0]), hex(x[1]), x[3]) for x in key_reads[:6]]}")
        except Exception as e:
            print(f"\n[scs({inp.decode('latin1')!r})] EXCEPTION: {e} at EIP=0x{mu.reg_read(UC_X86_REG_EIP):08X}")
            print(f"  APIs before crash: {api_log[-10:]}")
            break


if __name__ == "__main__":
    main()
