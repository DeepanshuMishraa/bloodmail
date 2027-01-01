#pragma once
#include <shobjidl.h>

static UINT taskbar_button, taskbar_created;
static bool taskbar_ready;
static int64_t badge_value;

static HICON badge_icon(void) {
    if (!badge_value) return NULL;
    enum { size = 32 };
    BITMAPINFO info = {.bmiHeader={.biSize=sizeof(BITMAPINFOHEADER), .biWidth=size, .biHeight=-size,
        .biPlanes=1, .biBitCount=32, .biCompression=BI_RGB}};
    uint32_t *pixels;
    HBITMAP image = CreateDIBSection(NULL, &info, DIB_RGB_COLORS, (void **)&pixels, NULL, 0);
    if (!image) return NULL;
    for (int i = 0; i < size * size; ++i) pixels[i] = 0xd42b42;
    if (badge_value > 0) {
        wchar_t text[4] = L"99+";
        if (badge_value < 100) swprintf(text, ARRAYSIZE(text), L"%d", (int)badge_value);
        int height = badge_value < 10 ? 26 : badge_value < 100 ? 21 : 15;
        HFONT font = CreateFontW(-height, 0, 0, 0, FW_BOLD, FALSE, FALSE, FALSE, DEFAULT_CHARSET,
            OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY, DEFAULT_PITCH, L"Segoe UI");
        HDC dc = CreateCompatibleDC(NULL);
        if (dc) {
            SelectObject(dc, image);
            if (font) SelectObject(dc, font);
            SetTextColor(dc, RGB(255, 255, 255));
            SetBkMode(dc, TRANSPARENT);
            RECT bounds = {0, 0, size, size};
            DrawTextW(dc, text, -1, &bounds, DT_CENTER | DT_VCENTER | DT_SINGLELINE);
            GdiFlush();
            DeleteDC(dc);
        }
        if (font) DeleteObject(font);
    }
    for (int i = 0; i < size * size; ++i) {
        int x = 2 * (i % size) + 1 - size, y = 2 * (i / size) + 1 - size;
        pixels[i] = x*x + y*y <= size*size ? pixels[i] | 0xff000000 : 0;
    }
    const BYTE clear[size * size / 8] = {0};
    HBITMAP mask = CreateBitmap(size, size, 1, 1, clear);
    ICONINFO icon = {.fIcon=TRUE, .hbmMask=mask, .hbmColor=image};
    HICON result = mask ? CreateIconIndirect(&icon) : NULL;
    if (mask) DeleteObject(mask);
    DeleteObject(image);
    return result;
}

static void badge_description(wchar_t *text, size_t length) {
    if (badge_value > 0) swprintf(text, length, L"Bloodmail: %lld unread", (long long)badge_value);
    else swprintf(text, length, L"%ls", badge_value ? L"Bloodmail: unread mail" : L"Bloodmail");
}

static bool background_icon(DWORD operation) {
    NOTIFYICONDATAW tray = {.cbSize=sizeof(tray), .hWnd=bm_hwnd, .uID=0,
        .uFlags=NIF_ICON | NIF_MESSAGE | NIF_TIP, .uCallbackMessage=BM_TRAY};
    HICON badge = badge_icon();
    tray.hIcon = badge ? badge : LoadIconW(GetModuleHandleW(NULL), MAKEINTRESOURCEW(1));
    if (!tray.hIcon) tray.hIcon = LoadIconW(NULL, IDI_APPLICATION);
    badge_description(tray.szTip, ARRAYSIZE(tray.szTip));
    bool ok = Shell_NotifyIconW(operation, &tray);
    if (badge) DestroyIcon(badge);
    return ok;
}

void bm_badge(int64_t value) {
    badge_value = value;
    if (!IsWindowVisible(bm_hwnd)) { background_icon(NIM_MODIFY); return; }
    if (!taskbar_ready) return;
    HRESULT init = CoInitializeEx(NULL, COINIT_APARTMENTTHREADED);
    if (FAILED(init) && init != RPC_E_CHANGED_MODE) return;
    ITaskbarList3 *bar;
    if (SUCCEEDED(CoCreateInstance(&CLSID_TaskbarList, NULL, CLSCTX_INPROC_SERVER, &IID_ITaskbarList3, (void **)&bar))) {
        if (SUCCEEDED(ITaskbarList3_HrInit(bar))) {
            wchar_t text[64];
            badge_description(text, ARRAYSIZE(text));
            HICON icon = badge_icon();
            ITaskbarList3_SetOverlayIcon(bar, bm_hwnd, icon, value ? text : NULL);
            if (icon) DestroyIcon(icon);
        }
        ITaskbarList3_Release(bar);
    }
    if (SUCCEEDED(init)) CoUninitialize();
}
