// Loaded by mine.lua. Intercept only the game executable's three cursor imports.
// Restore them on an explicit handoff. Windows retains its own pointer.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <string.h>

static volatile LONG64 pos;
static volatile LONG on;
static HWND win;
static BOOL(WINAPI *rGet)(LPPOINT);
static BOOL(WINAPI *rSet)(int, int);
static HWND(WINAPI *rAt)(POINT);
static void **sGet, **sSet, **sAt;

static BOOL WINAPI hGet(LPPOINT p) {
    if (on && p) {
        LONG64 v = pos;
        p->x = (LONG)v;
        p->y = (LONG)(v >> 32);
        return TRUE;
    }
    return rGet(p);
}

static BOOL moveVirtual(int x, int y) {
    pos = ((ULONG64)(DWORD)y << 32) | (LONG64)(DWORD)x;
    POINT c = {x, y};
    ScreenToClient(win, &c);
    PostMessageW(win, WM_MOUSEMOVE, 0, MAKELPARAM(c.x, c.y));
    return TRUE;
}

static BOOL WINAPI hSet(int x, int y) { return on ? moveVirtual(x, y) : rSet(x, y); }

// The story selector needs motion. Stop after two minutes even if the client disconnects.
static volatile LONG shake, running;
static DWORD WINAPI shaker(LPVOID _) {
    int i = 0;
    while (shake > 0 && on) {
        RECT r;
        GetClientRect(win, &r);
        int t = i * 12 % 1600 - 800;
        if (t < 0)
            t = -t;
        POINT c = {r.right * 38 / 100 + r.right * 24 / 100 * t / 800, r.bottom * 873 / 1000 + i % 5 * 4};
        ClientToScreen(win, &c);
        moveVirtual(c.x, c.y);
        i++;
        Sleep(40);
        InterlockedDecrement(&shake);
    }
    running = 0;
    return 0;
}

static HWND WINAPI hAt(POINT p) {
    if (on) {
        LONG64 v = pos;
        if (p.x == (LONG)v && p.y == (LONG)(v >> 32))
            return win;
    }
    return rAt(p);
}

static BOOL CALLBACK pick(HWND h, LPARAM l) {
    DWORD id;
    wchar_t c[64];
    GetWindowThreadProcessId(h, &id);
    if (id == GetCurrentProcessId() && IsWindowVisible(h) && GetClassNameW(h, c, 64) &&
        !wcscmp(c, L"UnrealWindow")) {
        *(HWND *)l = h;
        return FALSE;
    }
    return TRUE;
}

static void **slot(const char *fn) {
    BYTE *b = (BYTE *)GetModuleHandleW(NULL);
    IMAGE_NT_HEADERS *n = (IMAGE_NT_HEADERS *)(b + ((IMAGE_DOS_HEADER *)b)->e_lfanew);
    DWORD r = n->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT].VirtualAddress;
    if (!r)
        return 0;
    for (IMAGE_IMPORT_DESCRIPTOR *d = (void *)(b + r); d->Name; d++) {
        if (_stricmp((char *)b + d->Name, "user32.dll") || !d->OriginalFirstThunk)
            continue;
        IMAGE_THUNK_DATA *o = (void *)(b + d->OriginalFirstThunk), *f = (void *)(b + d->FirstThunk);
        for (; o->u1.AddressOfData; o++, f++)
            if (!IMAGE_SNAP_BY_ORDINAL(o->u1.Ordinal) &&
                !strcmp(((IMAGE_IMPORT_BY_NAME *)(b + o->u1.AddressOfData))->Name, fn))
                return (void **)&f->u1.Function;
    }
    return 0;
}

static void put(void **s, void *v) {
    DWORD k;
    if (s && VirtualProtect(s, 8, PAGE_READWRITE, &k)) {
        InterlockedExchangePointer(s, v);
        VirtualProtect(s, 8, k, &k);
    }
}

static void note(const char *t) {
    char p[MAX_PATH];
    HMODULE m;
    GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                           GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                       (char *)note, &m);
    GetModuleFileNameA(m, p, MAX_PATH);
    strcpy(strrchr(p, '\\') + 1, "vmouse.txt");
    HANDLE f = CreateFileA(p, GENERIC_WRITE, FILE_SHARE_READ, 0, CREATE_ALWAYS, 0, 0);
    DWORD w;
    if (f != INVALID_HANDLE_VALUE) {
        WriteFile(f, t, (DWORD)strlen(t), &w, 0);
        CloseHandle(f);
    }
}

__declspec(dllexport) int vm_shake(void *L) {
    shake = 3000;
    if (!InterlockedExchange(&running, 1))
        CloseHandle(CreateThread(0, 0, shaker, 0, 0, 0));
    return 0;
}

__declspec(dllexport) int vm_still(void *L) {
    shake = 0;
    return 0;
}

// Send Space to the game window alone. Keep the key down for 80 ms.
static DWORD WINAPI tapper(LPVOID v) {
    UINT k = (UINT)(UINT_PTR)v, c = MapVirtualKeyW(k, 0);
    PostMessageW(win, WM_KEYDOWN, k, 1 | c << 16);
    Sleep(80);
    PostMessageW(win, WM_KEYUP, k, 1 | (LPARAM)c << 16 | 0xC0000000);
    return 0;
}

__declspec(dllexport) int vm_space(void *L) {
    if (win)
        CloseHandle(CreateThread(0, 0, tapper, (LPVOID)(UINT_PTR)VK_SPACE, 0, 0));
    return 0;
}

__declspec(dllexport) int vm_on(void *L) {
    HMODULE me;
    // Keep callbacks valid when the Lua module reloads.
    GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_PIN,
                       (char *)vm_shake, &me);
    win = 0;
    EnumWindows(pick, (LPARAM)&win);
    if (!rGet) {
        sGet = slot("GetCursorPos");
        sSet = slot("SetCursorPos");
        sAt = slot("WindowFromPoint");
        if (sGet)
            rGet = *sGet;
        if (sSet)
            rSet = *sSet;
        if (sAt)
            rAt = *sAt;
    }
    if (!win || !sGet || !sSet || !sAt) {
        char t[99];
        wsprintfA(t, "off win=%d get=%d set=%d at=%d", !!win, !!sGet, !!sSet, !!sAt);
        note(t);
        return 0;
    }
    if (!on) {
        RECT r;
        GetClientRect(win, &r);
        POINT c = {r.right / 2, r.bottom * 94 / 100};
        ClientToScreen(win, &c);
        pos = ((ULONG64)(DWORD)c.y << 32) | (LONG64)(DWORD)c.x;
    }
    put(sGet, hGet);
    put(sSet, hSet);
    put(sAt, hAt);
    if (*sGet != hGet || *sSet != hSet || *sAt != hAt) {
        put(sGet, rGet);
        put(sSet, rSet);
        put(sAt, rAt);
        note("off: virtual pointer installation failed");
        return 0;
    }
    InterlockedExchange(&on, 1);
    note("on");
    return 0;
}

__declspec(dllexport) int vm_status(void *L) {
    DWORD pid = 0;
    if (win)
        GetWindowThreadProcessId(win, &pid);
    if (!on || pid != GetCurrentProcessId() || !sGet || *sGet != hGet ||
        !sSet || *sSet != hSet || !sAt || *sAt != hAt)
        note("unavailable");
    else if (!IsWindowVisible(win) || IsIconic(win))
        note("minimized");
    else
        note(GetForegroundWindow() == win ? "foreground" : "background");
    return 0;
}

__declspec(dllexport) int vm_off(void *L) {
    shake = 0;
    InterlockedExchange(&on, 0);
    if (rGet)
        put(sGet, rGet);
    if (rSet)
        put(sSet, rSet);
    if (rAt)
        put(sAt, rAt);
    note("off");
    return 0;
}
